#!/usr/bin/env Rscript
# 18. ÁBRA (6): Eredeti OCR (v1, 98 DPI) vs. Nagy felbontású + AI-javított korpusz (v2, 185–200 DPI + AI)
# Generált ábra: elemzes/fig_6_ocr_v1_vs_v2_minoseg.{png,svg}

suppressPackageStartupMessages({
  library(ggplot2)
  library(viridis)
  library(dplyr)
  library(tidyr)
  library(patchwork)
  library(ragg)
  library(svglite)
  library(scales)
})

elemzes_dir <- "elemzes"

base_editorial_theme <- function(base_size = 10.6) {
  theme_minimal(base_size = base_size, base_family = "sans") +
    theme(
      plot.title.position = "plot",
      plot.caption.position = "plot",
      plot.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.grid.minor = element_blank(),
      panel.grid.major = element_line(color = "#E5E7EB", linewidth = 0.35),
      plot.title = element_text(face = "bold", size = base_size + 2.3, color = "#0F172A", margin = margin(b = 3)),
      plot.subtitle = element_text(size = base_size - 0.6, color = "#475569", margin = margin(b = 9)),
      plot.caption = element_text(size = base_size - 2.0, color = "#64748B", hjust = 0, margin = margin(t = 10)),
      axis.title = element_text(face = "bold", size = base_size - 0.6, color = "#1E293B"),
      axis.text = element_text(size = base_size - 1.0, color = "#334155"),
      legend.title = element_text(face = "bold", size = base_size - 1.1, color = "#1E293B"),
      legend.text = element_text(size = base_size - 1.3, color = "#334155"),
      legend.box.just = "left",
      plot.margin = margin(12, 20, 10, 12)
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

m_df <- read.csv(file.path(elemzes_dir, "stat_v2_ocr_javitasok_osszesito.csv"), stringsAsFactors = FALSE)
cat_df <- read.csv(file.path(elemzes_dir, "stat_v2_ocr_javitasok_kategoria.csv"), stringsAsFactors = FALSE)

yr_comp <- m_df %>%
  group_by(year) %>%
  summarise(
    `v1: Eredeti OCR (98 DPI)` = sum(v1_garbled_lines),
    `v2 nyers: 185–200 DPI OCR` = sum(v2_hires_garbled_lines),
    `v2 végleges: 185–200 DPI + AI-lektorálás` = sum(v2_ai_final_garbled_lines),
    .groups = "drop"
  ) %>%
  mutate(year = as.character(year))

tot_row <- yr_comp %>%
  summarise(
    year = "Összesen\n(2010–2012)",
    `v1: Eredeti OCR (98 DPI)` = sum(`v1: Eredeti OCR (98 DPI)`),
    `v2 nyers: 185–200 DPI OCR` = sum(`v2 nyers: 185–200 DPI OCR`),
    `v2 végleges: 185–200 DPI + AI-lektorálás` = sum(`v2 végleges: 185–200 DPI + AI-lektorálás`)
  )

comp_long <- bind_rows(yr_comp, tot_row) %>%
  pivot_longer(cols = -year, names_to = "stage", values_to = "garbled_lines") %>%
  mutate(
    year = factor(year, levels = c("2010", "2011", "2012", "Összesen\n(2010–2012)")),
    stage = factor(
      stage,
      levels = c(
        "v1: Eredeti OCR (98 DPI)",
        "v2 nyers: 185–200 DPI OCR",
        "v2 végleges: 185–200 DPI + AI-lektorálás"
      )
    )
  )

max_g <- max(comp_long$garbled_lines)

p6_left <- ggplot(comp_long, aes(x = year, y = garbled_lines, fill = stage)) +
  geom_col(position = position_dodge(width = 0.76), width = 0.68, color = "#0F172A", linewidth = 0.3) +
  geom_text(
    aes(y = garbled_lines + max_g * 0.028, label = garbled_lines),
    position = position_dodge(width = 0.76),
    size = 3.0,
    fontface = "bold",
    color = "#0F172A"
  ) +
  scale_fill_manual(
    values = c(
      "v1: Eredeti OCR (98 DPI)" = "#440154",
      "v2 nyers: 185–200 DPI OCR" = "#21918C",
      "v2 végleges: 185–200 DPI + AI-lektorálás" = "#5EC962"
    ),
    name = "Szövegváltozat (a v1 érintetlen maradt):"
  ) +
  scale_y_continuous(limits = c(0, max_g * 1.16), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Sérült / torzult sorok száma változatonként",
    subtitle = "A 200 DPI-s OCR és az AI-lektorálás lépcsőzetes tisztító hatása",
    x = NULL,
    y = "Torzult szövegsorok száma (db)"
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.grid.major.x = element_blank(),
    axis.text.x = element_text(face = "bold", size = 10.0, color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(ncol = 1, title.position = "top"))

cat_plot <- cat_df %>%
  arrange(count) %>%
  mutate(category = factor(category, levels = category))

max_c <- max(cat_plot$count)

p6_right <- ggplot(cat_plot, aes(x = count, y = category, fill = count)) +
  geom_col(width = 0.68, color = "#0F172A", linewidth = 0.28) +
  geom_text(
    aes(x = count + max_c * 0.025, y = category, label = paste0(count, " db")),
    hjust = 0,
    size = 3.05,
    fontface = "bold",
    color = "#0F172A"
  ) +
  scale_fill_viridis_c(option = "D", begin = 0.22, end = 0.90, guide = "none") +
  scale_x_continuous(limits = c(0, max_c * 1.25), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Naplózott javítások és rekonstrukciók (v2)",
    subtitle = "Minden név-, tisztség-, intézmény- és képi oldaljavítás külön naplózva",
    x = "Javított elemek / sorok / oldalak száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", size = 9.2, color = "#0F172A")
  )

fig_6 <- (p6_left | p6_right) +
  plot_layout(widths = c(1.16, 1.10)) +
  plot_annotation(
    title = "Második kiadás (v2): nagy felbontású (185–200 DPI) OCR és teljes AI-lektorálás eredménye",
    subtitle = "Párhuzamos, nem-destruktív szövegkiadás a 126 kormányüléshez: 200 DPI-s újraolvasás, képi vízjel-rekonstrukció és név/intézmény-normalizálás",
    caption = "Forrás: Kormányülések összefoglalói (2010–2012, 126 ülés) – a v1 (98 DPI) és a v2 (185–200 DPI + AI vizuális és lexikális javítás) korpuszok összevetése.",
    theme = base_editorial_theme(11.0)
  )

save_both(fig_6, "fig_6_ocr_v1_vs_v2_minoseg", 15.8, 7.6)
