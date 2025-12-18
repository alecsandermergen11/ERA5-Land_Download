# ERA5-LAND Downloader & Aggregator

This repository contains a Python script for **downloading and processing ERA5-LAND data** from Google Earth Engine (GEE), including derived variable calculations, temporal aggregations (daily, monthly, yearly), and summary report generation.

The script supports downloads for both **manual coordinates** and **polygon shapefile/GeoJSON**, and allows multiple features with individual selection or area averaging.

---

## 🔹 Repository Structure

```
.
├── aoi_files/                # Folder for shapefiles or GeoJSON AOIs
├── era5_output/              # Output folder with CSVs and reports
├── environment.yml           # Conda environment with all dependencies
├── era5_downloader.py        # Main script
└── README.md                 # This file
```

**Folder description:**

- `aoi_files/` → Place your `.shp` or `.geojson` files for area extraction.  
- `era5_output/` → Folder where results are automatically saved (hourly, daily, monthly, yearly, climatology, and summary report).  

---

## 🔹 Requirements

- [Python 3.11+](https://www.python.org/downloads/)
- [Conda / Miniconda](https://docs.conda.io/en/latest/miniconda.html)
- Google Earth Engine account: [https://earthengine.google.com/](https://earthengine.google.com/)

---

## 🔹 GEE Configuration

The script requires authentication with Google Earth Engine:

1. The script will ask if you want to authenticate (`y/n`).
2. Optionally, provide the **GCP/GEE Project ID** or leave blank.
3. After authentication, the session will initialize and you can start downloading data.

> Note: If you are already authenticated in the terminal, the script will attempt to use that session.

---

## 🔹 Usage

Run the main script:

```bash
python era5_downloader.py
```

Interactive workflow:

1. **Choose AOI mode**  
   - `S` → Select shapefile/GeoJSON from `aoi_files/`  
   - `C` → Enter manual coordinates (point)

2. **If AOI shapefile/GeoJSON:**  
   - Select column to identify features (optional)  
   - Choose to:  
     - Average all features  
     - Process all features individually  
     - Select specific features

3. **Enter download period**  
   - Start and end date (`YYYY-MM-DD`)  
   - UTC offset (e.g., -3, 0, 2)

4. **Select ERA5-LAND variables**  
   - Choose individually or `all`  

5. **Define chunk size (days)**  
   - Recommended 30  

6. **Define number of processor cores for multiprocessing**  
   - Default uses all cores minus 1  

7. The script will:  
   - Download data expanded ±1 day to compensate for timezone offset  
   - Trim the dataset to the exact user-defined period  
   - Convert units (K → °C, J/m² → W/m², m → mm)  
   - Perform temporal aggregations: daily, monthly, yearly  
   - Generate monthly climatology  
   - Save CSVs and summary report (`era5_summary.txt`)  

---

## 🔹 Output

For each AOI/point, the script generates the following structure inside `era5_output/<AOI_NAME>/`:

```
era5_hourly.csv          # Hourly data
era5_daily.csv           # Daily aggregates
era5_monthly.csv         # Monthly aggregates
era5_annual.csv          # Yearly aggregates
era5_climatology.csv     # Monthly climatology (average over all years)
era5_summary.txt         # Summary of period, main statistics, and AOI info
```

---

## 🔹 Derived Variables Calculated

In addition to the original ERA5-LAND variables, the script calculates:

| Variable | Description |
|----------|-------------|
| rH       | Relative humidity (%) |
| LWin     | Incoming longwave radiation (W/m²) |
| LWout    | Net longwave radiation (W/m²) |
| Rg       | Incoming solar radiation (W/m²) |
| SWout    | Net solar radiation (W/m²) |

---

## 🔹 Tips

- For long periods (several years), use **chunk_days=30** and multiple cores (`n_workers`) to speed up download.  
- Ensure shapefiles are in **EPSG:4326** or let the script reproject automatically.  
- The script logs any download errors or features without data to the terminal.  

---

## 🔹 Contact / Support

For questions or issues, please open an **issue** in this repository or contact: `alecsandermergen@gmail.com`.

