#!/usr/bin/env Rscript
# 18–19. ÁBRA:
#   - fig_7a_magyarorszag_foldrajzi_hoterkep.{png,svg} (Magyarország hőtérkép-réteges településtérképe + toplista)
#   - fig_7b_kulfoldi_orszagok.{png,svg}              (Magyarországon kívül említett külföldi országok térképe + rangsora)

suppressPackageStartupMessages({
  library(ggplot2)
  library(viridis)
  library(dplyr)
  library(sf)
  library(maps)
  library(ggrepel)
  library(patchwork)
  library(ragg)
  library(svglite)
  library(scales)
})

sf::sf_use_s2(FALSE)
args <- commandArgs(trailingOnly = TRUE)
elemzes_dir <- if (length(args) >= 1) args[1] else "elemzes"
dir.create(elemzes_dir, recursive = TRUE, showWarnings = FALSE)
ed_tag <- if (grepl("v2", elemzes_dir)) "v2 nagy felbontású + AI-lektorált korpusz" else "v1 eredeti (98 DPI) OCR-korpusz"

base_editorial_theme <- function(base_size = 10.5) {
  theme_minimal(base_size = base_size, base_family = "sans") +
    theme(
      plot.title.position = "plot",
      plot.caption.position = "plot",
      plot.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.grid.minor = element_blank(),
      panel.grid.major = element_line(color = "#E5E7EB", linewidth = 0.35),
      plot.title = element_text(face = "bold", size = base_size + 2.3, color = "#0F172A", margin = margin(b = 3)),
      plot.subtitle = element_text(size = base_size - 0.5, color = "#475569", margin = margin(b = 9)),
      plot.caption = element_text(size = base_size - 2.0, color = "#64748B", hjust = 0, margin = margin(t = 10)),
      axis.title = element_text(face = "bold", size = base_size - 0.6, color = "#1E293B"),
      axis.text = element_text(size = base_size - 1.0, color = "#334155"),
      legend.title = element_text(face = "bold", size = base_size - 1.1, color = "#1E293B"),
      legend.text = element_text(size = base_size - 1.4, color = "#334155"),
      legend.box.just = "left",
      plot.margin = margin(12, 18, 10, 12)
    )
}

save_both <- function(plot_obj, base_name, width_in, height_in) {
  png_path <- file.path(elemzes_dir, paste0(base_name, ".png"))
  svg_path <- file.path(elemzes_dir, paste0(base_name, ".svg"))
  ragg::agg_png(png_path, width = width_in, height = height_in, units = "in", res = 220, background = "#FCFCFA")
  print(plot_obj)
  dev.off()
  svglite::svglite(svg_path, width = width_in, height = height_in, bg = "#FCFCFA")
  print(plot_obj)
  dev.off()
  message("Saved: ", png_path, " & ", svg_path)
}

# ==============================================================================
# 18. ÁBRA (7A): MAGYARORSZÁG FÖLDRAJZI HŐTÉRKÉPE (HEATMAP OVERLAY + MEGYEHATÁROK)
# ==============================================================================
counties_sf <- sf::st_read("data/hungary_counties_gadm41.geojson", quiet = TRUE)
hu_border <- sf::st_union(counties_sf)
places_df <- read.csv(file.path(elemzes_dir, "stat_7b_magyar_telepulesek.csv"), stringsAsFactors = FALSE)

# Számítsunk finom felbontású Gauss-kernel hőtérképet Magyarország határain belül
lon_seq <- seq(16.08, 22.92, by = 0.026)
lat_seq <- seq(45.72, 48.60, by = 0.018)
grid_df <- expand.grid(lon = lon_seq, lat = lat_seq)

grid_pts <- sf::st_as_sf(grid_df, coords = c("lon", "lat"), crs = sf::st_crs(counties_sf))
inside_idx <- lengths(sf::st_intersects(grid_pts, hu_border)) > 0
grid_in <- grid_df[inside_idx, , drop = FALSE]

# Izotróp km-alapú Gauss-sűrűség (1 fok lat ~ 111 km, 1 fok lon ~ 75.5 km a 47.2° szélességen)
sigma_km <- 23.0
intens <- numeric(nrow(grid_in))
for (i in seq_len(nrow(places_df))) {
  dx_km <- (grid_in$lon - places_df$lon[i]) * 75.5
  dy_km <- (grid_in$lat - places_df$lat[i]) * 111.0
  d2 <- dx_km^2 + dy_km^2
  intens <- intens + places_df$heatmap_weight[i] * exp(-d2 / (2 * sigma_km^2))
}
grid_in$intensity <- intens / max(intens)

# Top 26 település feliratozása ütközésmentesen (ggrepel)
label_places <- places_df %>%
  arrange(desc(mentions_count), desc(meetings_count)) %>%
  slice_head(n = 26) %>%
  mutate(lbl = paste0(place, " (", mentions_count, ")"))

p7a_map <- ggplot() +
  geom_tile(data = grid_in, aes(x = lon, y = lat, fill = intensity), width = 0.028, height = 0.020) +
  geom_sf(data = counties_sf, fill = NA, color = "#334155", linewidth = 0.28, alpha = 0.55) +
  geom_sf(data = hu_border, fill = NA, color = "#0F172A", linewidth = 0.85) +
  geom_point(
    data = places_df,
    aes(x = lon, y = lat, size = pmin(mentions_count, 35)),
    shape = 21,
    fill = "#0F172A",
    color = "#FFFFFF",
    stroke = 0.55,
    alpha = 0.88
  ) +
  ggrepel::geom_label_repel(
    data = label_places,
    aes(x = lon, y = lat, label = lbl),
    size = 2.65,
    fontface = "bold",
    color = "#0F172A",
    fill = alpha("#FFFFFF", 0.88),
    label.size = 0.20,
    label.padding = unit(0.14, "lines"),
    box.padding = 0.26,
    point.padding = 0.20,
    max.overlaps = 35,
    min.segment.length = 0.1,
    segment.color = "#1E293B",
    segment.size = 0.32,
    seed = 42
  ) +
  scale_fill_viridis_c(
    option = "A",
    direction = -1,
    begin = 0.03,
    end = 0.96,
    labels = c("Alacsony", "", "Közepes", "", "Csúcsintenzitás"),
    breaks = c(0.05, 0.25, 0.50, 0.75, 0.98),
    name = "Hőtérkép-intenzitás:"
  ) +
  scale_size_continuous(range = c(1.8, 6.2), guide = "none") +
  coord_sf(xlim = c(16.05, 22.95), ylim = c(45.70, 48.62), expand = FALSE) +
  labs(
    title = "A) Magyarország földrajzi említési hőtérképe (heatmap overlay, 2010–2012)",
    subtitle = "Megyehatárokkal és a legtöbbször említett városokkal/községekkel (a 'Budapest, 201x.' keltezések kiszűrve)",
    x = NULL,
    y = NULL
  ) +
  base_editorial_theme(10.2) +
  theme(
    axis.text = element_blank(),
    axis.ticks = element_blank(),
    panel.grid.major = element_blank(),
    legend.position = "bottom",
    legend.key.width = unit(1.6, "cm")
  )

top_places_bar <- places_df %>%
  slice_head(n = 20) %>%
  arrange(mentions_count, meetings_count) %>%
  mutate(
    place_lbl = paste0(place, " (", county, ")"),
    place_lbl = factor(place_lbl, levels = place_lbl),
    bar_txt = sprintf("%d említés (%d ülés)", mentions_count, meetings_count)
  )

max_pm <- max(top_places_bar$mentions_count)

p7a_right <- ggplot(top_places_bar, aes(x = mentions_count, y = place_lbl, fill = log1p(mentions_count))) +
  geom_col(width = 0.70, color = "#0F172A", linewidth = 0.25) +
  geom_text(
    aes(x = mentions_count + max_pm * 0.025, y = place_lbl, label = bar_txt),
    hjust = 0,
    size = 2.80,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_viridis_c(option = "A", direction = -1, begin = 0.15, end = 0.88, guide = "none") +
  scale_x_continuous(limits = c(0, max_pm * 1.46), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Top 20 említett hazai település",
    subtitle = "Válsághelyszínek, nagyvárosok és kihelyezett ülések",
    x = "Tartalmi szöveges említések száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", size = 8.7, color = "#0F172A")
  )

fig_7a <- (p7a_map | p7a_right) +
  plot_layout(widths = c(1.52, 1.0)) +
  plot_annotation(
    title = "Hol járt a kormány figyelme? Magyarországi települések említési hőtérképe (2010–2012)",
    subtitle = "Budapest mellett a vörösiszap-katasztrófa (Kolontár, Devecser, Ajka), a borsodi árvíz (Felsőzsolca), a Hortobágy, Debrecen, Tokaj és a nyugati ipari/kastélypontok rajzolnak gócpontot",
    caption = paste0("Forrás: Kormányülések összefoglalói (", ed_tag, ", 2010–2012) + GeoNames HU koordináták és GADM 4.1 megyehatárok. A 'Budapest, 201x.' keltezési sorok kiszűrve."),
    theme = base_editorial_theme(11.0)
  )

save_both(fig_7a, "fig_7a_magyarorszag_foldrajzi_hoterkep", 16.2, 8.4)

# ==============================================================================
# 19. ÁBRA (7B): MAGYARORSZÁGON KÍVÜL EMLÍTETT KÜLFÖLDI ORSZÁGOK TÉRKÉPE ÉS LISTÁJA
# ==============================================================================
countries_df <- read.csv(file.path(elemzes_dir, "stat_7c_kulfoldi_orszagok.csv"), stringsAsFactors = FALSE)

# Világtérkép -> Európa + Közel-Kelet + Kaukázus kivágás
world_sf <- sf::st_as_sf(maps::map("world", plot = FALSE, fill = TRUE))

iso_to_map_id <- c(
  "SVK" = "Slovakia",
  "ROU" = "Romania",
  "HRV" = "Croatia",
  "AUT" = "Austria",
  "UKR" = "Ukraine",
  "SRB" = "Serbia",
  "SVN" = "Slovenia",
  "DEU" = "Germany",
  "FRA" = "France",
  "USA" = "USA",
  "RUS" = "Russia",
  "BGR" = "Bulgaria",
  "POL" = "Poland",
  "CZE" = "Czech Republic",
  "GBR" = "UK",
  "CHN" = "China",
  "BEL" = "Belgium",
  "ESP" = "Spain",
  "NOR" = "Norway",
  "CHE" = "Switzerland",
  "AFG" = "Afghanistan",
  "XKX" = "Kosovo",
  "ISL" = "Iceland",
  "LIE" = "Liechtenstein",
  "ITA" = "Italy",
  "JPN" = "Japan",
  "TUR" = "Turkey",
  "ISR" = "Israel",
  "AZE" = "Azerbaijan",
  "GEO" = "Georgia",
  "KOR" = "South Korea",
  "EGY" = "Egypt",
  "SYR" = "Syria",
  "PRT" = "Portugal",
  "FIN" = "Finland",
  "SWE" = "Sweden",
  "LVA" = "Latvia",
  "LTU" = "Lithuania",
  "ALB" = "Albania",
  "MEX" = "Mexico",
  "NZL" = "New Zealand",
  "GRC" = "Greece",
  "IRL" = "Ireland",
  "CYP" = "Cyprus",
  "DNK" = "Denmark",
  "NLD" = "Netherlands",
  "KAZ" = "Kazakhstan",
  "VNM" = "Vietnam",
  "IND" = "India"
)

countries_map_join <- countries_df %>%
  mutate(map_id = iso_to_map_id[iso3]) %>%
  filter(!is.na(map_id))

world_joined <- world_sf %>%
  left_join(countries_map_join, by = c("ID" = "map_id"))

p7b_map <- ggplot() +
  geom_sf(
    data = world_joined,
    aes(fill = meetings_count),
    color = "#64748B",
    linewidth = 0.22
  ) +
  geom_sf(
    data = world_joined %>% filter(ID == "Hungary"),
    fill = "#DC2626",
    color = "#0F172A",
    linewidth = 0.65
  ) +
  annotate(
    "label",
    x = 19.5, y = 47.2,
    label = "MAGYARORSZÁG",
    size = 2.4, fontface = "bold", fill = "#DC2626", color = "#FFFFFF", label.size = 0.2
  ) +
  scale_fill_viridis_c(
    option = "D",
    direction = -1,
    na.value = "#F1F5F9",
    begin = 0.12,
    end = 0.92,
    name = "Érintett kormányülések száma:"
  ) +
  coord_sf(xlim = c(-12, 51), ylim = c(33, 66), expand = FALSE) +
  labs(
    title = "A) Európai és közeli országok említési gyakorisága",
    subtitle = "A szomszédos államok (Románia, Szlovákia, Horvátország) és a nagy EU-partnerek dominálnak",
    x = NULL,
    y = NULL
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.background = element_rect(fill = "#E0F2FE", color = NA),
    panel.grid.major = element_blank(),
    axis.text = element_blank(),
    axis.ticks = element_blank(),
    legend.position = "bottom",
    legend.key.width = unit(1.5, "cm")
  )

top_c_bar <- countries_df %>%
  slice_head(n = 26) %>%
  arrange(meetings_count, mentions_count) %>%
  mutate(
    country = factor(country, levels = country),
    lbl = sprintf("%d ülés (%d említés)", meetings_count, mentions_count)
  )

max_cm <- max(top_c_bar$meetings_count)

p7b_right <- ggplot(top_c_bar, aes(x = meetings_count, y = country, fill = region)) +
  geom_col(width = 0.70, color = "#0F172A", linewidth = 0.25) +
  geom_text(
    aes(x = meetings_count + max_cm * 0.03, y = country, label = lbl),
    hjust = 0,
    size = 2.75,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_viridis_d(option = "D", begin = 0.12, end = 0.90, name = "Térség:") +
  scale_x_continuous(limits = c(0, max_cm * 1.48), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Leggyakrabban említett külföldi országok (Top 26)",
    subtitle = paste0("Összesen ", nrow(countries_df), " külföldi állam szerepel a 126 ülés jegyzőkönyveiben"),
    x = "Érintett kormányülések száma (db)",
    y = NULL
  ) +
  base_editorial_theme(9.9) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", size = 8.6, color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(ncol = 2))

fig_7b <- (p7b_map | p7b_right) +
  plot_layout(widths = c(1.12, 1.18)) +
  plot_annotation(
    title = "Külpolitikai horizont: Magyarországon kívül említett külföldi országok a kormányüléseken (2010–2012)",
    subtitle = "A 2011-es EU-elnökség (horvát csatlakozás, román/bolgár Schengen), a szomszédságpolitika, az USA/Oroszország/Kína trió és az ISAF-misszió rajzolódik ki",
    caption = paste0("Forrás: Kormányülések összefoglalói (", ed_tag, ", 2010–2012, 126 ülés). A teljes országlista a weboldal kereshető táblázatában és a stat_7c_kulfoldi_orszagok.csv fájlban érhető el."),
    theme = base_editorial_theme(11.0)
  )

save_both(fig_7b, "fig_7b_kulfoldi_orszagok", 16.2, 8.6)
