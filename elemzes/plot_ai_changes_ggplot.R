#!/usr/bin/env Rscript
# 20. ÁBRA: fig_8_ai_javitas_hatasa.{png,svg}
#   Mit változtatott az AI-javítás? A sima OCR (v1) és az AI-feljavított OCR (v2)
#   kimeneteinek összevetése (a build_ai_changes_report.py CSV-iből).
#   Használat: Rscript elemzes/plot_ai_changes_ggplot.R [elemzes/v2]

suppressPackageStartupMessages({
  library(ggplot2)
  library(dplyr)
  library(tidyr)
  library(patchwork)
  library(ragg)
  library(svglite)
  library(scales)
})

args <- commandArgs(trailingOnly = TRUE)
out_dir <- if (length(args) >= 1) args[1] else "elemzes/v2"

theme_ed <- function(base_size = 10.3) {
  theme_minimal(base_size = base_size, base_family = "sans") +
    theme(
      plot.title.position = "plot",
      plot.caption.position = "plot",
      plot.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.grid.minor = element_blank(),
      panel.grid.major.y = element_blank(),
      panel.grid.major.x = element_line(color = "#E5E7EB", linewidth = 0.35),
      plot.title = element_text(face = "bold", size = base_size + 1.6, color = "#0F172A", margin = margin(b = 3)),
      plot.subtitle = element_text(size = base_size - 0.8, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = base_size - 2.0, color = "#64748B", hjust = 0, margin = margin(t = 8)),
      axis.title = element_text(face = "bold", size = base_size - 0.8, color = "#1E293B"),
      axis.text = element_text(size = base_size - 1.2, color = "#334155"),
      legend.position = "top",
      legend.justification = "left",
      legend.title = element_blank(),
      plot.margin = margin(10, 16, 8, 10)
    )
}

col_up <- "#0F766E"
col_down <- "#B91C1C"
fmt_d <- function(x) ifelse(x > 0, paste0("+", format(x, big.mark = " ", trim = TRUE)), format(x, big.mark = " ", trim = TRUE))

# --- A: KPI-különbségek (abszolút Δ) -----------------------------------------
kpi <- read.csv(file.path(out_dir, "stat_v2_valtozasok_kpi.csv"), encoding = "UTF-8", check.names = FALSE) %>%
  filter(unit == "" | is.na(unit)) %>%
  mutate(label = paste0(metric, "  (", format(v1, big.mark = " ", trim = TRUE), " → ", format(v2, big.mark = " ", trim = TRUE), ")"),
         label = factor(label, levels = label[order(delta)]),
         dir = ifelse(delta >= 0, "több a v2-ben", "kevesebb a v2-ben"))

pA <- ggplot(kpi, aes(x = delta, y = label, fill = dir)) +
  geom_col(width = 0.68) +
  geom_vline(xintercept = 0, color = "#334155", linewidth = 0.4) +
  geom_text(aes(label = fmt_d(delta), hjust = ifelse(delta >= 0, -0.18, 1.18)), size = 3.1, color = "#0F172A", fontface = "bold") +
  scale_fill_manual(values = c("több a v2-ben" = col_up, "kevesebb a v2-ben" = col_down)) +
  scale_x_continuous(expand = expansion(mult = c(0.12, 0.16))) +
  labs(title = "A) Fő mutatók: v1 → v2 különbség",
       subtitle = "Zárójelben: sima OCR (v1) → AI-javított OCR (v2) érték",
       x = "Különbség (v2 − v1)", y = NULL) +
  theme_ed()

# --- B: kormánytagonkénti eltérés -------------------------------------------
mem <- read.csv(file.path(out_dir, "stat_v2_valtozasok_kormanytagok.csv"), encoding = "UTF-8", check.names = FALSE) %>%
  filter(all_delta != 0 | solo_delta != 0) %>%
  arrange(desc(all_delta)) %>%
  head(14) %>%
  mutate(person = factor(person, levels = rev(person))) %>%
  select(person, `Egyéni előterjesztés` = solo_delta, `Összes szerep (egyéni + közös)` = all_delta) %>%
  pivot_longer(-person, names_to = "metric", values_to = "delta")

pB <- ggplot(mem, aes(x = delta, y = person, fill = metric)) +
  geom_col(position = position_dodge(width = 0.75), width = 0.7) +
  geom_vline(xintercept = 0, color = "#334155", linewidth = 0.4) +
  geom_text(aes(label = fmt_d(delta), hjust = ifelse(delta >= 0, -0.2, 1.2)),
            position = position_dodge(width = 0.75), size = 2.7, color = "#0F172A") +
  scale_fill_manual(values = c("Egyéni előterjesztés" = "#93C5FD", "Összes szerep (egyéni + közös)" = "#1D4ED8")) +
  scale_x_continuous(expand = expansion(mult = c(0.08, 0.14))) +
  labs(title = "B) Kormánytagonkénti előterjesztői különbség",
       subtitle = "Ahol az AI-javítás után több (vagy kevesebb) előterjesztés lett az illető nevéhez kötve",
       x = "Különbség (v2 − v1)", y = NULL) +
  theme_ed()

# --- C: szakterület és döntéstípus ------------------------------------------
dom <- read.csv(file.path(out_dir, "stat_v2_valtozasok_temakorok.csv"), encoding = "UTF-8", check.names = FALSE) %>%
  filter(delta != 0) %>%
  mutate(lab = paste0(label, " (", kind, ")"),
         lab = factor(lab, levels = lab[order(delta)]),
         dir = ifelse(delta >= 0, "több a v2-ben", "kevesebb a v2-ben"))

pC <- ggplot(dom, aes(x = delta, y = lab, fill = dir)) +
  geom_col(width = 0.68, show.legend = FALSE) +
  geom_vline(xintercept = 0, color = "#334155", linewidth = 0.4) +
  geom_text(aes(label = fmt_d(delta), hjust = ifelse(delta >= 0, -0.2, 1.2)), size = 2.9, color = "#0F172A") +
  scale_fill_manual(values = c("több a v2-ben" = col_up, "kevesebb a v2-ben" = col_down)) +
  scale_x_continuous(expand = expansion(mult = c(0.14, 0.16))) +
  labs(title = "C) Szakterületi és döntéstípus-besorolás változása",
       x = "Különbség (v2 − v1)", y = NULL) +
  theme_ed()

# --- D: évenkénti témák -------------------------------------------------------
yr <- read.csv(file.path(out_dir, "stat_v2_valtozasok_evek.csv"), encoding = "UTF-8") %>%
  pivot_longer(c(v1, v2), names_to = "ed", values_to = "n") %>%
  mutate(ed = recode(ed, v1 = "Sima OCR (v1)", v2 = "AI-javított OCR (v2)"),
         ed = factor(ed, levels = c("Sima OCR (v1)", "AI-javított OCR (v2)")),
         year = factor(year))
yr_lab <- read.csv(file.path(out_dir, "stat_v2_valtozasok_evek.csv"), encoding = "UTF-8")

pD <- ggplot(yr, aes(x = year, y = n, fill = ed)) +
  geom_col(position = position_dodge(width = 0.78), width = 0.72) +
  geom_text(aes(label = format(n, big.mark = " ")), position = position_dodge(width = 0.78), vjust = -0.4, size = 2.9) +
  geom_text(data = yr_lab, aes(x = factor(year), y = pmax(v1, v2) * 1.13, label = fmt_d(delta)),
            inherit.aes = FALSE, fontface = "bold", color = col_up, size = 3.3) +
  scale_fill_manual(values = c("Sima OCR (v1)" = "#CBD5E1", "AI-javított OCR (v2)" = "#7C3AED")) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.2)), labels = label_number(big.mark = " ")) +
  labs(title = "D) Tárgyalt témák évenként", x = NULL, y = "Témák és alpontok") +
  theme_ed() +
  theme(panel.grid.major.y = element_line(color = "#E5E7EB", linewidth = 0.35), panel.grid.major.x = element_blank())

fig <- (pA | pB) / (pC | pD) +
  plot_layout(heights = c(1.15, 1)) +
  plot_annotation(
    title = "Mit változtatott az AI-javítás? — sima OCR (v1) vs. AI-feljavított OCR (v2), 2010–2012",
    subtitle = "126 kormányülés · 1 041 oldal · 185–200 DPI újra-OCR + 90 képi oldalrekonstrukció + 2 652 AI-kifejezésszabály",
    caption = "Forrás: feloldott kormányülési összefoglalók; build_ai_changes_report.py (v1 és v2 kimenetek összevetése). A v1 adatok változatlanok maradtak.",
    theme = theme_ed(11.2)
  )

png_path <- file.path(out_dir, "fig_8_ai_javitas_hatasa.png")
svg_path <- file.path(out_dir, "fig_8_ai_javitas_hatasa.svg")
ragg::agg_png(png_path, width = 15, height = 11, units = "in", res = 200, background = "#FCFCFA")
print(fig)
invisible(dev.off())
svglite::svglite(svg_path, width = 15, height = 11, bg = "#FCFCFA")
print(fig)
invisible(dev.off())
message("Saved: ", png_path, " & ", svg_path)
