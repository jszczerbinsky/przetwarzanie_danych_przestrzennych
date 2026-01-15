import streamlit as st
import geopandas as gpd
import rasterio
import rasterio.features
import numpy as np
import re
import matplotlib.pyplot as plt
from shapely.geometry import mapping
from rasterio.transform import array_bounds

# =============================
# Konfiguracja
# =============================
st.set_page_config(layout="wide")
st.title("📡 Sentinel-2 – Streamlit GIS – Multi-Index Viewer")

# =============================
# Funkcje
# =============================
def extract_band_name(filename):
    m = re.search(r'_B([0-9]{2}A?)_', filename)
    return f"B{m.group(1)}" if m else None

def normalize(arr):
    arr = np.nan_to_num(arr)
    p2, p98 = np.percentile(arr, (2, 98))
    return np.clip((arr - p2) / (p98 - p2 + 1e-6), 0, 1)

# =============================
# Upload plików
# =============================
col1, col2 = st.columns(2)

with col1:
    vector_file = st.file_uploader("GeoJSON", type="geojson")

with col2:
    raster_files = st.file_uploader(
        "Sentinel-2 TIFFs",
        type=["tif", "tiff"],
        accept_multiple_files=True
    )

# =============================
# Wczytanie wektora
# =============================
gdf = None
if vector_file:
    gdf = gpd.read_file(vector_file)
    st.write(gdf.drop(columns="geometry"))

# =============================
# Wczytanie rasterów
# =============================
band_rasters = {}

if raster_files:
    for f in raster_files:
        band = extract_band_name(f.name)
        if not band:
            continue
        with rasterio.open(f) as src:
            band_rasters[band] = {
                "data": src.read(1).astype(float),
                "transform": src.transform,
                "crs": src.crs,
                "shape": src.shape,
            }

# =============================
# Wizualizacja
# =============================
if band_rasters:

    option = st.selectbox("Tryb", ["NDVI", "NDWI", "GNDVI", "NBR", "SAVI", "True Color"])
    show_polygons = st.checkbox("Pokaż granice poligonów", True)
    show_values = st.checkbox("Pokaż średnie wartości", True)

    fig, ax = plt.subplots(figsize=(10, 10))

    ref = next(iter(band_rasters.values()))
    h, w = ref["shape"]
    bounds = array_bounds(h, w, ref["transform"])
    extent = (bounds[0], bounds[2], bounds[1], bounds[3])

    index_array = None

    # =============================
    # Obliczanie indeksów
    # =============================
    # potrzebne pasma
    red = band_rasters.get("B04", {}).get("data")
    green = band_rasters.get("B03", {}).get("data")
    blue = band_rasters.get("B02", {}).get("data")
    nir = band_rasters.get("B08", {}).get("data")
    swir2 = band_rasters.get("B12", {}).get("data")

    if option == "NDVI" and red is not None and nir is not None:
        index_array = (nir - red) / (nir + red + 1e-6)
        ax.imshow(normalize(index_array), cmap="RdYlGn", extent=extent, origin="upper")
        ax.set_title("NDVI")

    elif option == "NDWI" and green is not None and nir is not None:
        index_array = (green - nir) / (green + nir + 1e-6)
        ax.imshow(normalize(index_array), cmap="Blues", extent=extent, origin="upper")
        ax.set_title("NDWI")

    elif option == "GNDVI" and green is not None and nir is not None:
        index_array = (nir - green) / (nir + green + 1e-6)
        ax.imshow(normalize(index_array), cmap="RdYlGn", extent=extent, origin="upper")
        ax.set_title("GNDVI")

    elif option == "NBR" and nir is not None and swir2 is not None:
        index_array = (nir - swir2) / (nir + swir2 + 1e-6)
        ax.imshow(normalize(index_array), cmap="Oranges", extent=extent, origin="upper")
        ax.set_title("NBR")

    elif option == "SAVI" and red is not None and nir is not None:
        index_array = ((nir - red) / (nir + red + 0.5)) * 1.5
        ax.imshow(normalize(index_array), cmap="RdYlGn", extent=extent, origin="upper")
        ax.set_title("SAVI")

    elif option == "True Color" and red is not None and green is not None and blue is not None:
        rgb = np.dstack((normalize(red), normalize(green), normalize(blue)))
        ax.imshow(rgb, extent=extent, origin="upper")
        ax.set_title("True Color")

    # =============================
    # Poligony + średnie wartości
    # =============================
    if gdf is not None and show_polygons:

        if gdf.crs != ref["crs"]:
            gdf = gdf.to_crs(ref["crs"])

        # Półprzezroczysty fill + granice
        gdf.plot(ax=ax, facecolor='green', alpha=0.3, edgecolor='black', linewidth=1)

        if index_array is not None and show_values:
            means = []
            for _, row in gdf.iterrows():
                mask = rasterio.features.geometry_mask(
                    [mapping(row.geometry)],
                    out_shape=index_array.shape,
                    transform=ref["transform"],
                    invert=True
                )
                mean_val = np.nanmean(index_array[mask])
                means.append(mean_val)

                if not np.isnan(mean_val):
                    x, y = row.geometry.centroid.coords[0]
                    ax.text(
                        x, y,
                        f"{mean_val:.2f}",
                        ha="center",
                        va="center",
                        fontsize=9,
                        color="black",
                        bbox=dict(facecolor="white", alpha=0.6, edgecolor="none")
                    )
            gdf["mean_index"] = means
            st.write(gdf.drop(columns="geometry")[["mean_index"]])

    ax.axis("off")
    st.pyplot(fig)

