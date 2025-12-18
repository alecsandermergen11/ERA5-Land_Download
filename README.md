# Projeto de Download de Dados ERA5-Land

Este script baixa dados horários do ERA5-Land para áreas de interesse (AOIs) definidas por arquivos vetoriais (Shapefile/GeoJSON) ou coordenadas pontuais.

## 🚀 Configuração do Ambiente

Este projeto usa **Conda** para gerenciar suas dependências, garantindo uma instalação robusta e reprodutível, especialmente para pacotes geoespaciais.

### Pré-requisitos

* [Miniconda](https://docs.conda.io/en/latest/miniconda.html) (recomendado) ou [Anaconda](https://www.anaconda.com/products/distribution).

### Passos para Instalação

1.  **Clone ou Baixe o Repositório**
    ```bash
    git clone https://seu-repositorio-url/projeto-era5.git
    cd projeto-era5
    ```
    *(Ou apenas baixe o ZIP e extraia os arquivos)*

2.  **Crie o Ambiente Conda**
    Abra um terminal (Prompt do Anaconda ou Terminal) e execute o seguinte comando. Isso irá ler o arquivo `environment.yml` e instalar todas as dependências em um novo ambiente chamado `gee_era5_download`:
    ```bash
    conda env create -f environment.yml
    ```
    Isso pode levar alguns minutos.

3.  **Ative o Ambiente**
    Sempre que for executar o script, você deve primeiro ativar este ambiente:
    ```bash
    conda activate gee_era5_download
    ```
    Você verá `(gee_era5_download)` no início do seu prompt.

4.  **Autentique o Earth Engine (Apenas na primeira vez)**
    O script irá perguntar se você deseja autenticar, mas você também pode fazer isso com antecedência no terminal:
    ```bash
    earthengine authenticate
    ```
    Siga as instruções para colar o token de autenticação.

## 🏃 Como Executar o Script

1.  Certifique-se de que seu ambiente esteja ativo:
    ```bash
    conda activate gee_era5_download
    ```
2.  Coloque seus arquivos `.shp` ou `.geojson` na pasta `aoi_files`.
3.  Execute o script:
    ```bash
    python Download_ERA5_data.py
    ```
4.  Siga as instruções interativas no terminal. Os resultados serão salvos na pasta `era5_output`.

---
## 🔄 Atualizando o Ambiente

Se você adicionar um novo pacote ao `environment.yml`, pode atualizar o ambiente existente com o seguinte comando:

```bash
conda env update --file environment.yml --prune
```