import ee
import geemap
import geopandas as gpd
import pandas as pd
from datetime import timedelta
from pathlib import Path
import os
import json
from tqdm import tqdm
import multiprocessing
from functools import partial
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

# ======================
# 🛰️ CONFIGURAÇÕES GERAIS
# ======================
OUTPUT_DIR = Path("era5_output")
AOI_DIR = Path("aoi_files")
AOI_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# ======================
# 📦 VARIÁVEIS ERA5-LAND
# ======================
ERA5_VARIABLES = {
    "temperature_2m": "Air temperature at 2 m (K)",
    "dewpoint_temperature_2m": "Dewpoint temperature at 2 m (K)",
    "surface_solar_radiation_downwards_hourly": "Incoming surface solar radiation (J m^-2)",
    "surface_net_solar_radiation_hourly": "Surface net solar radiation (J m^-2)",
    "surface_thermal_radiation_downwards_hourly": "Incoming longwave radiation (J m^-2)",
    "surface_net_thermal_radiation_hourly": "Surface net longwave radiation (J m^-2)",
    "total_precipitation_hourly": "Total precipitation (m)",
    "surface_pressure": "Surface pressure (Pa)",
    "u_component_of_wind_10m": "U wind component (m s^-1)",
    "v_component_of_wind_10m": "V wind component (m s^-1)",
    "volumetric_soil_water_layer_1": "Volumetric soil water layer 1 (m³ m⁻³)",
    "volumetric_soil_water_layer_2": "Volumetric soil water layer 2 (m³ m⁻³)",
    "volumetric_soil_water_layer_3": "Volumetric soil water layer 3 (m³ m⁻³)",
    "volumetric_soil_water_layer_4": "Volumetric soil water layer 4 (m³ m⁻³)",
    "skin_temperature": "Skin temperature (K)",
    "soil_temperature_level_1": "Soil temperature level 1 (K)",
    "soil_temperature_level_2": "Soil temperature level 2 (K)",
    "soil_temperature_level_3": "Soil temperature level 3 (K)",
    "soil_temperature_level_4": "Soil temperature level 4 (K)"
}

# ======================
# ⚙️ FUNÇÕES AUXILIARES
# ======================

def select_bands_interactive():
    print("\nVariáveis ERA5-LAND disponíveis (use vírgula ou 'all'):\n")
    for i, (var, desc) in enumerate(ERA5_VARIABLES.items(), start=1):
        print(f"{i:3}) {var:35} - {desc}")
    choice = input("\nSua escolha (ex: 1,2,5-7 ou 'all'): ").strip()
    
    if choice.lower() == "all":
        return list(ERA5_VARIABLES.keys())

    selected = []
    for part in choice.split(","):
        if "-" in part:
            start, end = part.split("-")
            for i in range(int(start), int(end) + 1):
                selected.append(list(ERA5_VARIABLES.keys())[i - 1])
        else:
            selected.append(list(ERA5_VARIABLES.keys())[int(part) - 1])
    return selected

def authenticate_gee():
    resp = input("\nPara iniciar é necessário autenticar com o Google Earth Engine! Autenticar agora? [y/N]: ").strip().lower()
    project_id = input("Cole aqui seu project_id (GCP/GEE) ou deixe em branco caso seu terminal já esteja autenticado: ").strip()
    
    if resp != "y":
        print("Tentando inicializar sessão pré-autenticada...")
        try:
            # Inicialização sem autenticação explícita
            ee.Initialize(opt_url='https://earthengine.googleapis.com')
            print("Earth Engine inicializado com sucesso (sessão existente).")
        except Exception as e:
            print(f"Falha ao inicializar. Tentando autenticar... {e}")
            ee.Authenticate()
            ee.Initialize(project=project_id if project_id else None, opt_url='https://earthengine.googleapis.com')
            print("Earth Engine autenticado e inicializado com sucesso.")
    else:
        ee.Authenticate()
        ee.Initialize(project=project_id if project_id else None, opt_url='https://earthengine.googleapis.com')
        print("Earth Engine autenticado e inicializado com sucesso.")

def _sanitize_name(name):
    """Limpa um nome para ser seguro para arquivos e pastas."""
    # Converte para string, caso seja numérico (como o 'fid' 1.0)
    name_str = str(name)
    # Remove o ".0" se for um float
    if name_str.endswith('.0'):
        name_str = name_str[:-2]
    return name_str.replace(' ', '_').replace('.', '_').replace('/', '_').replace('\\', '_')

def choose_aoi():
    """
    MODIFICADO: Carrega um arquivo AOI, permite ao usuário escolher a
    coluna de identificação e, em seguida, quais feições processar.
    
    Retorna:
        list: Uma lista de tuplos. Cada tuplo é (aoi_name, ee_geometry, reducer).
              Retorna None se houver erro ou o usuário sair.
    """
    print(f"\nColoque seus arquivos .shp/.geojson na pasta: {AOI_DIR.resolve()}")
    files = list(AOI_DIR.glob("*.shp")) + list(AOI_DIR.glob("*.geojson"))
    if not files:
        print("❌ Nenhum arquivo encontrado em aoi_files/")
        return None
    print("\nArquivos encontrados:")
    for i, f in enumerate(files, 1):
        print(f"   {i}) {f.name}")
    
    try:
        choice = int(input(f"Escolha o número do arquivo AOI (1-{len(files)}): "))
        path = files[choice - 1]
        base_name = path.stem
    except (ValueError, IndexError):
        print("❌ Escolha inválida.")
        return None

    print(f"Carregando {path.name}...")
    try:
        gdf = gpd.read_file(path)
    except Exception as e:
        print(f"❌ Erro ao ler o arquivo: {e}")
        return None
    
    # Sempre reprojeta para WGS84 (EPSG:4326) que o GEE usa
    try:
        gdf = gdf.to_crs("EPSG:4326")
    except Exception as e:
        print(f"❌ Erro ao reprojetar o arquivo para EPSG:4326: {e}")
        return None
        
    num_features = len(gdf)
    tasks = [] # Lista de (name, geometry, reducer)

    if num_features == 0:
        print("❌ O arquivo está vazio (0 feições).")
        return None
    
    elif num_features == 1:
        print("Encontrada 1 feição. Usando a média da geometria desta feição.")
        geom = gdf.geometry.iloc[0]
        ee_region = ee.Geometry(geom.__geo_interface__)
        tasks.append((base_name, ee_region, ee.Reducer.mean()))
        return tasks

    else:
        # === INÍCIO DA NOVA LÓGICA: ESCOLHA DA COLUNA ===
        print(f"\nO arquivo '{path.name}' contém {num_features} feições.")
        
        # Lista todas as colunas exceto a de geometria
        id_cols_available = [col for col in gdf.columns if col != gdf.geometry.name]
        id_col = None
        feature_names = []

        if not id_cols_available:
            print("Nenhuma coluna de metadados encontrada. Usando índice numérico.")
            feature_names = [f"Feicao_{i}" for i in gdf.index]
        else:
            print("\nQual coluna usar para identificar as feições?")
            for i, col in enumerate(id_cols_available, 1):
                print(f" {i}) Coluna '{col}'")
            print(f" {len(id_cols_available) + 1}) Usar índice numérico (ex: Feicao_1, Feicao_2...)")
            
            try:
                col_choice_input = input(f"Escolha (1-{len(id_cols_available) + 1}): ").strip()
                if not col_choice_input: # Se o usuário apertar Enter
                    raise ValueError("Nenhuma escolha feita.")
                    
                col_choice = int(col_choice_input)
                
                if 1 <= col_choice <= len(id_cols_available):
                    id_col = id_cols_available[col_choice - 1]
                    print(f"Usando coluna '{id_col}' para nomear as feições.")
                    feature_names = gdf[id_col].tolist()
                elif col_choice == len(id_cols_available) + 1:
                    print("Usando índice numérico para nomear as feições.")
                    feature_names = [f"Feicao_{i}" for i in gdf.index]
                else:
                    raise ValueError("Escolha fora do intervalo.")
            except ValueError as e:
                print(f"❌ Escolha inválida ({e}). Usando índice numérico por padrão.")
                feature_names = [f"Feicao_{i}" for i in gdf.index]
        
        # === INÍCIO DA NOVA LÓGICA: ESCOLHA DAS FEIÇÕES ===
        
        print("\nFeições disponíveis para download:")
        print("-" * 40)
        for i, name in enumerate(feature_names, 1):
            print(f" {i:3}) {name}")
        print("-" * 40)
        print(f" (A) Baixar a MÉDIA de TODAS as {num_features} feições (1 arquivo)")
        print(f" (B) Baixar CADA feição INDIVIDUALMENTE ({num_features} arquivos)")
        print(f" (0) Sair")
        
        choice = input(
            "\nSua escolha?\n"
            " - Digite números (ex: 1, 3, 5-6) para feições específicas.\n"
            " - Digite A, B, ou 0 para as opções do menu.\n"
            "Sua escolha: "
        ).strip().lower()

        try:
            if choice == '0':
                return None
            
            elif choice == 'a':
                # MÉDIA DE TODAS
                print("Calculando a união de todas as feições...")
                dissolved_geom = gdf.geometry.unary_union
                ee_region = ee.Geometry(dissolved_geom.__geo_interface__)
                tasks.append((f"{base_name}_MEDIA_TOTAL", ee_region, ee.Reducer.mean()))
                return tasks

            elif choice == 'b':
                # TODAS INDIVIDUALMENTE
                print("Criando tarefas para cada feição individual...")
                for i, name in enumerate(feature_names):
                    geom = gdf.geometry.iloc[i]
                    ee_region = ee.Geometry(geom.__geo_interface__)
                    tasks.append((f"{base_name}_{_sanitize_name(name)}", ee_region, ee.Reducer.mean()))
                return tasks

            else:
                # UMA OU MÚLTIPLAS FEICÕES (ex: "1" ou "1, 3, 5-6")
                indices_to_process = set()
                for part in choice.split(','):
                    part = part.strip()
                    if '-' in part:
                        start, end = part.split('-')
                        start_idx = int(start) - 1
                        end_idx = int(end) - 1
                        if start_idx < 0 or end_idx >= num_features or start_idx > end_idx:
                            raise ValueError(f"Intervalo '{part}' inválido.")
                        for i in range(start_idx, end_idx + 1):
                            indices_to_process.add(i)
                    else:
                        if not part: continue # Ignora vírgulas extras (ex: 1,,2)
                        idx = int(part) - 1
                        if idx < 0 or idx >= num_features:
                            raise ValueError(f"Índice '{part}' inválido.")
                        indices_to_process.add(idx)
                
                if not indices_to_process:
                    raise ValueError("Nenhuma seleção válida.")

                print(f"Criando tarefas para {len(indices_to_process)} feições selecionadas...")
                for idx in sorted(list(indices_to_process)):
                    name = feature_names[idx]
                    geom = gdf.geometry.iloc[idx]
                    ee_region = ee.Geometry(geom.__geo_interface__)
                    tasks.append((f"{base_name}_{_sanitize_name(name)}", ee_region, ee.Reducer.mean()))
                return tasks
                
        except ValueError as e:
            print(f"❌ Entrada inválida: {e}. Encerrando.")
            return None

def _calculate_derived_variables(image):
    """Calcula radiação líquida e RH derivadas"""
    t_c = image.select('temperature_2m').subtract(273.15)
    td_c = image.select('dewpoint_temperature_2m').subtract(273.15)
    rh = t_c.expression('100 * (exp((17.625 * Td)/(243.04 + Td)) / exp((17.625 * T)/(243.04 + T)))',
                        {'T': t_c, 'Td': td_c}).rename('rH')
    LWin = image.select('surface_thermal_radiation_downwards_hourly').rename('LWin')
    LWnet = image.select('surface_net_thermal_radiation_hourly')
    LWout = LWin.subtract(LWnet).rename('LWout')
    Rg = image.select('surface_solar_radiation_downwards_hourly').rename('Rg')
    SWnet = image.select('surface_net_solar_radiation_hourly')
    SWout = Rg.subtract(SWnet).rename('SWout')
    return image.addBands([rh, LWin, LWout, Rg, SWout])

def fetch_era5_chunk(period, geometry, reducer, variables):
    """
    MODIFICADO: Extrai dados ERA5 para um período (chunk) para uma GEOMETRIA
    usando um REDUCER específico.
    """
    try:
        # Inicializa GEE dentro de cada processo
        # Usar geemap.ee_initialize() pode ser mais robusto em multiprocessing
        try:
            ee.Initialize(opt_url='https://earthengine.googleapis.com')
        except Exception:
            # Se já inicializado, apenas continua
            pass
        
        start_date, end_date = period
        primary_bands = variables.copy()

        # Bandas de radiação para cálculo de derivadas
        radiation_bands = [
            'surface_solar_radiation_downwards_hourly',
            'surface_net_solar_radiation_hourly',
            'surface_thermal_radiation_downwards_hourly',
            'surface_net_thermal_radiation_hourly'
        ]
        # Adiciona bandas de radiação se estiverem entre as solicitadas
        if any(b in primary_bands for b in radiation_bands):
            for b in radiation_bands:
                if b not in primary_bands:
                    primary_bands.append(b)

        # Carrega coleção e seleciona apenas bandas originais
        collection = ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY")\
                         .filterDate(start_date, end_date)\
                         .select(primary_bands)

        # Calcula variáveis derivadas se houver radiação
        if any(b in radiation_bands for b in variables):
            collection = collection.map(_calculate_derived_variables)

        # Define bandas finais a extrair: só aquelas que realmente existem na coleção
        available_bands = collection.first().bandNames().getInfo()
        final_vars = [v for v in variables + ['rH', 'Rg', 'LWin', 'LWout', 'SWout'] if v in available_bands]

        # Extrai os valores
        def extract(image):
            # MODIFICADO: Usa o reducer e geometria passados
            values = image.select(final_vars).reduceRegion(
                reducer=reducer,
                geometry=geometry,
                scale=11132  # Escala nativa aproximada do ERA5-Land (0.1 deg)
            )
            return ee.Feature(None, values).set("timestamp", image.date().format())

        features = collection.map(extract)
        return features.getInfo()

    except Exception as e:
        return {"error": f"Erro no período {period}: {e}"}

def run_download(aoi_name, geometry, reducer, start, end, utc_offset, variables, chunk_days, n_workers):
    """
    MODIFICADO: Aceita 'geometry' e 'reducer' em vez de 'point'.
    """
    print(f"\nExtraindo dados ERA5-LAND de {start} a {end} para '{aoi_name}'...")
    extended_start = (pd.to_datetime(start) - timedelta(days=2)).strftime("%Y-%m-%d")
    extended_end = (pd.to_datetime(end) + timedelta(days=2)).strftime("%Y-%m-%d")
    print(f"Período ajustado: {extended_start} → {extended_end}")

    # Divide em chunks
    periods = []
    current = pd.to_datetime(extended_start)
    final = pd.to_datetime(extended_end)
    while current < final:
        next_ = min(current + timedelta(days=chunk_days), final)
        periods.append((current.strftime("%Y-%m-%d"), next_.strftime("%Y-%m-%d")))
        current = next_

    print(f"\nDividido em {len(periods)} períodos (chunk_days={chunk_days}).")
    output_folder = OUTPUT_DIR / aoi_name
    output_folder.mkdir(parents=True, exist_ok=True)

    # MODIFICADO: Passa 'geometry' e 'reducer' para o worker
    worker = partial(fetch_era5_chunk, geometry=geometry, reducer=reducer, variables=variables)
    
    # Define o método de início do multiprocessing (bom para macOS/Windows)
    try:
        multiprocessing.set_start_method('spawn', force=True)
    except RuntimeError:
        # Ignora se já estiver definido ou não for suportado
        pass 
        
    with multiprocessing.Pool(n_workers) as pool:
        results = list(tqdm(pool.imap(worker, periods), total=len(periods), desc=f"Baixando ({aoi_name})"))

    dfs, errors = [], []
    for res in results:
        if isinstance(res, dict) and "error" in res:
            errors.append(res["error"])
            continue
        if "features" in res and res["features"]:
            df = pd.DataFrame([f["properties"] for f in res["features"]])
            dfs.append(df)

    if errors:
        print(f"\n⚠️ Alguns períodos para '{aoi_name}' apresentaram erros:")
        for e in errors[:10]:
            print(" -", e)

    if not dfs:
        print(f"❌ Nenhum dado foi obtido para '{aoi_name}'.")
        return

    df = pd.concat(dfs).dropna(axis=1, how="all")
    if "timestamp" not in df.columns:
        print(f"❌ Coluna 'timestamp' não encontrada nos resultados para '{aoi_name}'. Verificando dados: {df.head()}")
        return
        
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    if utc_offset:
        try:
            df["timestamp"] += pd.to_timedelta(int(utc_offset), unit="h")
        except ValueError:
            print(f"⚠️ UTC offset '{utc_offset}' inválido. Ignorando.")
            
    df.sort_values("timestamp", inplace=True)
    df.set_index("timestamp", inplace=True)
    df = df[~df.index.duplicated(keep="first")]

    # ===========================
    # 🔹 CORTE PELO PERÍODO EXATO
    # ===========================
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end) + pd.Timedelta(days=1)  # inclui o dia final inteiro
    df = df.loc[(df.index >= start_ts) & (df.index <= end_ts)]

    if df.empty:
        print(f"❌ Nenhum dado disponível para '{aoi_name}' dentro do período solicitado ({start} → {end}).")
        return

    # Conversões
    for col in df.columns:
        if col in ['temperature_2m', 'skin_temperature'] or "temperature" in col:
            df[col] = df[col] - 273.15  # K → °C
        if col in ['Rg','LWin','LWout','SWout', 'surface_solar_radiation_downwards_hourly',
                   'surface_net_solar_radiation_hourly',
                   'surface_thermal_radiation_downwards_hourly',
                   'surface_net_thermal_radiation_hourly']:
            df[col] = df[col] / 3600.0  # J/m² → W/m²
        if col in ['total_precipitation_hourly']:
            # Converte m → mm
            df[col] = df[col] * 1000.0

    # Renomeia colunas para padrão
    df.rename(columns={c: f"era5_{c}" for c in df.columns}, inplace=True)

    # ===========================
    # 📁 SALVAR CSVs E RELATÓRIO
    # ===========================

    # Salva CSVs horários
    df.to_csv(output_folder / "era5_hourly.csv")

    # Variáveis acumulativas (precipitação, evaporação, runoff)
    accum_vars = [col for col in df.columns if any(x in col for x in [
        "precipitation", "evaporation", "runoff"
    ])]
    mean_vars = [col for col in df.columns if col not in accum_vars]

    # --- Diário ---
    df_daily = pd.concat([
        df[mean_vars].resample("D").mean(),
        df[accum_vars].resample("D").sum()
    ], axis=1).dropna(how='all')
    df_daily.to_csv(output_folder / "era5_daily.csv")

    # --- Mensal ---
    df_monthly = pd.concat([
        df[mean_vars].resample("M").mean(),
        df[accum_vars].resample("M").sum()
    ], axis=1).dropna(how='all')
    df_monthly.to_csv(output_folder / "era5_monthly.csv")

    # --- Anual ---
    df_annual = pd.concat([
        df[mean_vars].resample("Y").mean(),
        df[accum_vars].resample("Y").sum()
    ], axis=1).dropna(how='all')
    df_annual.to_csv(output_folder / "era5_annual.csv")

    # --- Climatologia mensal ---
    # Primeiro, agrega mensalmente
    df_monthly_temp = pd.concat([
        df[mean_vars].resample("M").mean(),
        df[accum_vars].resample("M").sum()
    ], axis=1).dropna(how='all')

    # Depois, calculamos a média entre os meses de todos os anos
    if not df_monthly_temp.empty:
        df_clim = df_monthly_temp.groupby(df_monthly_temp.index.month).mean()
        df_clim.to_csv(output_folder / "era5_climatology.csv")

    # ===========================
    # 🧾 RELATÓRIO RESUMO
    # ===========================
    summary_path = output_folder / "era5_summary.txt"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("=== RESUMO ERA5-LAND ===\n")
        f.write(f"AOI/Ponto: {aoi_name}\n")

        # <--- INÍCIO DA MODIFICAÇÃO --->
        # Adiciona informações de localização (Ponto ou Polígono)
        try:
            # Pega a informação da geometria (isso faz uma chamada .getInfo())
            geom_info = geometry.getInfo() 
            geom_type = geom_info.get('type')

            if geom_type == 'Point':
                coords = geom_info.get('coordinates')
                if coords:
                    f.write(f"Modo de Extração: Ponto Específico\n")
                    f.write(f"Coordenadas (Lon, Lat): {coords[0]:.4f}, {coords[1]:.4f}\n")
            elif geom_type in ['Polygon', 'MultiPolygon']:
                f.write(f"Modo de Extração: Média da Área (Polígono)\n")
            else:
                f.write(f"Modo de Extração: {geom_type}\n")
        except Exception as e:
            # Falha silenciosa se .getInfo() der problema
            print(f"Não foi possível obter info da geometria para o relatório: {e}")
            f.write(f"Modo de Extração: N/A\n")
        # <--- FIM DA MODIFICAÇÃO --->

        f.write(f"Período: {start} → {end}\n")
        f.write(f"UTC offset: {utc_offset or '0'}\n")
        f.write(f"Nº registros horários: {len(df)}\n\n")

        def write_stat(title, col, unit, stat_func):
            if col in df.columns:
                try:
                    value = stat_func(df[col])
                    f.write(f"{title:<45}: {value:.2f} {unit}\n")
                except Exception:
                    f.write(f"{title:<45}: N/A\n")

        # Principais variáveis
        write_stat("Temperatura média do ar (°C)", "era5_temperature_2m", "°C", lambda x: x.mean())
        write_stat("Temperatura da superfície (°C)", "era5_skin_temperature", "°C", lambda x: x.mean())
        write_stat("Radiação solar média (Rg)", "era5_Rg", "W/m²", lambda x: x.mean())
        write_stat("Umidade relativa média", "era5_rH", "%", lambda x: x.mean())
        write_stat("Precipitação total", "era5_total_precipitation_hourly", "mm", lambda x: x.sum())

        f.write("\n=== Estatísticas Anuais ===\n")
        if not df_annual.empty:
            for year, row in df_annual.iterrows():
                year_label = year.strftime("%Y")
                f.write(f"Ano {year_label}: ")
                stats = []
                if "era5_total_precipitation_hourly" in row:
                    stats.append(f"Precipitação {row['era5_total_precipitation_hourly']:.1f} mm")
                if "era5_temperature_2m" in row:
                    stats.append(f"T média {row['era5_temperature_2m']:.1f} °C")
                f.write(", ".join(stats) + "\n")
        else:
            f.write("N/A\n")

    print(f"\n✅ Download, agregações e relatório salvos em: {output_folder.resolve()}")


# ======================
# 🚀 EXECUÇÃO PRINCIPAL
# ======================
if __name__ == "__main__":
    authenticate_gee()

    print("\n=== Seleção da área de interesse (AOI) ===")
    mode = input("Se você deseja usar um shapefile pressione (S) Para baixar usando coordenadas manuais pressione (C)? [S/C]: ").strip().lower()
    
    tasks = [] # Lista de tarefas (aoi_name, geometry, reducer)

    if mode == "c":
        try:
            lat = float(input("Latitude (ex: -10.1234): "))
            lon = float(input("Longitude (ex: -50.4567): "))
            aoi_name = f"POINT_{lat:.4f}_{lon:.4f}".replace('.', '_').replace('-', 'neg')
            geometry = ee.Geometry.Point(lon, lat)
            # Para um ponto, usamos o redutor 'first'
            reducer = ee.Reducer.first()
            tasks.append((aoi_name, geometry, reducer))
            print(f"Usando ponto manual: {aoi_name}")
        except ValueError:
            print("❌ Coordenadas inválidas. Encerrando.")
            exit()
    else:
        # MODIFICADO: choose_aoi() agora retorna uma lista de tarefas
        tasks = choose_aoi()
        if not tasks:
            print("Nenhuma AOI selecionada ou erro. Encerrando.")
            exit()

    start_date = input("Data inicial do pedido (YYYY-MM-DD): ").strip()
    end_date = input("Data final do pedido (YYYY-MM-DD): ").strip()
    utc_offset = input("Defina o UTC offset da área (Fuso horario (GMT)) (ex -3, 0, 2): ").strip() or None

    selected_vars = select_bands_interactive()

    available = ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY").first().bandNames().getInfo()
    valid_vars = [v for v in selected_vars if v in available]
    missing = [v for v in selected_vars if v not in available]
    if missing:
        print(f"\n⚠️ As seguintes bandas não existem nesta coleção e serão ignoradas:\n  {', '.join(missing)}")
    if not valid_vars:
        print("❌ Nenhuma variável válida selecionada. Encerrando.")
        exit()

    chunk_days = int(input("Defina quantos dias terá cada bloco de processamento (Recomendado 30): ") or 30)
    default_workers = max(1, multiprocessing.cpu_count() - 1)
    n_workers = int(input(f"Defina o número de núcleos do processador dedicados a tarefa (Núcleos disponíveis {default_workers}): ") or default_workers)

    # MODIFICADO: Loop sobre a lista de tarefas
    print(f"\nEncontradas {len(tasks)} tarefa(s) para processar.")
    
    for i, (aoi_name, geometry, reducer) in enumerate(tasks, 1):
        print("\n" + "="*50)
        print(f"🚀 INICIANDO TAREFA {i}/{len(tasks)}: {aoi_name}")
        print("="*50)
        run_download(
            aoi_name=aoi_name, 
            geometry=geometry, 
            reducer=reducer, 
            start=start_date, 
            end=end_date, 
            utc_offset=utc_offset, 
            variables=valid_vars, 
            chunk_days=chunk_days, 
            n_workers=n_workers
        )

    print("\n🎉 Todas as tarefas foram concluídas.")