#!/usr/bin/env Rscript
# Kulisszák mögötti kormányzási mechanizmusok (14–17. ábra, ggplot2 + viridis + geom_violin)
# Generált ábrák (PNG 220 DPI + SVG):
#   - fig_5a_hatarido_szigor.{png,svg}
#   - fig_5b_zart_hatarozatok_es_jogforrasok.{png,svg}
#   - fig_5c_napirend_elott.{png,svg}
#   - fig_5d_penzosszegek_milliardok.{png,svg}

suppressPackageStartupMessages({
  library(ggplot2)
  library(viridis)
  library(dplyr)
  library(tidyr)
  library(patchwork)
  library(ggbeeswarm)
  library(ragg)
  library(svglite)
  library(scales)
})

args <- commandArgs(trailingOnly = TRUE)
elemzes_dir <- if (length(args) >= 1) args[1] else "elemzes"
dir.create(elemzes_dir, recursive = TRUE, showWarnings = FALSE)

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
# 14. ÁBRA (5A): HATÁRIDŐ-SZIGOR ('HATÁRIDŐ: AZONNAL' VS. NAPTÁRI HATÁRIDŐK)
# ==============================================================================
hat_min <- read.csv(file.path(elemzes_dir, "stat_5a_hataridok_felelos.csv"), stringsAsFactors = FALSE)
hat_days <- read.csv(file.path(elemzes_dir, "stat_5a_hataridok_egyedi_napok.csv"), stringsAsFactors = FALSE)

hat_min_clean <- hat_min %>%
  filter(ministry != "Valamennyi miniszter") %>%
  arrange(total_tasks)

min_levels_5a <- hat_min_clean$ministry

hat_long <- hat_min_clean %>%
  transmute(
    ministry = factor(ministry, levels = min_levels_5a),
    `Azonnal (0 nap)` = azonnal_count,
    `Következő ülésre / 1–7 nap` = within_7d_count,
    `Rövid távú (8–30 nap)` = d8_30_count,
    `Közép- és hosszú távú (31+ nap)` = d31_plus_count,
    `Folyamatos / eljáráshoz kötött` = folyamatos_count + event_bound_count
  ) %>%
  pivot_longer(
    cols = -ministry,
    names_to = "urgency",
    values_to = "cnt"
  ) %>%
  mutate(
    urgency = factor(
      urgency,
      levels = c(
        "Folyamatos / eljáráshoz kötött",
        "Közép- és hosszú távú (31+ nap)",
        "Rövid távú (8–30 nap)",
        "Következő ülésre / 1–7 nap",
        "Azonnal (0 nap)"
      )
    )
  )

hat_lbl <- hat_min_clean %>%
  mutate(
    ministry = factor(ministry, levels = min_levels_5a),
    lbl = sprintf("%d db (%.0f%% ≤7 nap | %d azonnal)", total_tasks, urgent_le7d_pct, azonnal_count)
  )

p5a_left <- ggplot(hat_long, aes(x = cnt, y = ministry, fill = urgency)) +
  geom_col(width = 0.72, color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = hat_lbl,
    aes(x = total_tasks + 3.5, y = ministry, label = lbl),
    inherit.aes = FALSE,
    hjust = 0,
    size = 2.95,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_manual(
    values = c(
      "Azonnal (0 nap)" = "#FDE725",
      "Következő ülésre / 1–7 nap" = "#5EC962",
      "Rövid távú (8–30 nap)" = "#21918C",
      "Közép- és hosszú távú (31+ nap)" = "#3B528B",
      "Folyamatos / eljáráshoz kötött" = "#440154"
    ),
    breaks = c(
      "Azonnal (0 nap)",
      "Következő ülésre / 1–7 nap",
      "Rövid távú (8–30 nap)",
      "Közép- és hosszú távú (31+ nap)",
      "Folyamatos / eljáráshoz kötött"
    ),
    name = "Határidő-kategória:"
  ) +
  scale_x_continuous(limits = c(0, 255), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Felelős tárcákra kiszabott feladatok száma és sürgőssége",
    subtitle = "A jegyzőkönyvi 'Felelős:' és 'Határidő:' párok alapján (581 határidős záradék)",
    x = "Kiszabott határidős feladatok száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.3) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(nrow = 3, byrow = TRUE))

violin_mins <- hat_days %>%
  count(ministry) %>%
  filter(n >= 12) %>%
  pull(ministry)

hat_days_v <- hat_days %>%
  filter(ministry %in% violin_mins, delta_days <= 365) %>%
  mutate(
    ministry = factor(ministry, levels = intersect(min_levels_5a, violin_mins)),
    plot_days = delta_days + 0.8
  )

p5a_right <- ggplot(hat_days_v, aes(x = plot_days, y = ministry, fill = ministry)) +
  geom_vline(xintercept = 7 + 0.8, linetype = "dashed", color = "#DC2626", linewidth = 0.45) +
  geom_vline(xintercept = 30 + 0.8, linetype = "dotted", color = "#475569", linewidth = 0.45) +
  geom_violin(trim = TRUE, alpha = 0.72, color = "#1E293B", linewidth = 0.35, scale = "width", width = 0.72) +
  geom_boxplot(width = 0.18, outlier.shape = NA, fill = "#FFFFFF", color = "#0F172A", alpha = 0.9, linewidth = 0.4) +
  ggbeeswarm::geom_quasirandom(orientation = "y", size = 1.15, alpha = 0.42, color = "#0F172A", width = 0.22) +
  annotate(
    "text", x = 7 + 0.8, y = length(violin_mins) + 0.50,
    label = "1 hét (7 nap)", color = "#DC2626", size = 2.8, fontface = "bold", hjust = 0.5
  ) +
  annotate(
    "text", x = 30 + 0.8, y = length(violin_mins) + 0.50,
    label = "1 hónap (30 nap)", color = "#475569", size = 2.8, fontface = "bold", hjust = 0.5
  ) +
  scale_fill_viridis_d(option = "D", begin = 0.18, end = 0.88, guide = "none") +
  scale_x_log10(
    breaks = c(0.8, 1.8, 7.8, 14.8, 30.8, 90.8, 180.8, 365.8),
    labels = c("Azonnal\n(0 nap)", "1 nap", "7 nap", "14 nap", "30 nap", "90 nap", "180 nap", "1 év"),
    limits = c(0.7, 460)
  ) +
  scale_y_discrete(expand = expansion(add = c(0.55, 0.78))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Hány napot kaptak a miniszterek a végrehajtásra? (Eloszlás)",
    subtitle = "Az ülés napjától a határidőig számított átfutási idő (hegedűdiagram + medián)",
    x = "Átfutási idő az üléstől a határidőig (napok, logaritmikus skála)",
    y = NULL
  ) +
  base_editorial_theme(10.3) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    axis.text.x = element_text(size = 8.5)
  )

fig_5a <- (p5a_left | p5a_right) +
  plot_layout(widths = c(1.12, 1.0)) +
  plot_annotation(
    title = "Rövid pórázon a kabinet: 'Határidő: azonnal' és végrehajtási tempó tárcánként (2010–2012)",
    subtitle = "Az 581 határidős jegyzőkönyvi feladat harmada (33,9%) legfeljebb egyhetes vagy azonnali határidőt kapott; a BM hosszabb kodifikációs ciklusokkal dolgozott",
    caption = "Forrás: Kormányülések összefoglalói (2010–2012, 126 ülés) – 'Felelős:' és 'Határidő:' záradékok szövegbányászata. A B) panel a naptári/azonnali dátumhoz kötött feladatokat ábrázolja (n ≥ 12/tárca).",
    theme = base_editorial_theme(11.0)
  )

save_both(fig_5a, "fig_5a_hatarido_szigor", 15.2, 7.8)

# ==============================================================================
# 15. ÁBRA (5B): JOGFORRÁSI SZERKEZET ÉS ZÁRT ('2000/3000-ES') / MINŐSÍTETT DÖNTÉSEK
# ==============================================================================
leg_df <- read.csv(file.path(elemzes_dir, "stat_5b_jogszabaly_es_nyilvanossag.csv"), stringsAsFactors = FALSE)
closed_tarca <- read.csv(file.path(elemzes_dir, "stat_5b_zart_hatarozatok_tarca.csv"), stringsAsFactors = FALSE)
closed_list <- read.csv(file.path(elemzes_dir, "stat_5b_zart_hatarozatok_lista.csv"), stringsAsFactors = FALSE)

tier_levels <- c(
  "Zárt (2000/3000-es) határozat vagy minősített ügy",
  "Belső jegyzőkönyvi állásfoglalás / jelentés / mandátum",
  "Nyilvános Korm. határozat / utasítás (1000-es / feladat)",
  "Kormányrendelet (Magyar Közlöny)",
  "Törvényjavaslat / OGY-előterjesztés (Parlament)"
)

leg_plot_df <- leg_df %>%
  mutate(
    year = factor(year, levels = rev(c("2010", "2011", "2012", "Összesen (2010–2012)"))),
    instrument_tier = factor(instrument_tier, levels = tier_levels),
    lbl = ifelse(share_pct >= 6.0, sprintf("%.1f%%", share_pct), "")
  )

p5b_tl <- ggplot(leg_plot_df, aes(x = share_pct, y = year, fill = instrument_tier)) +
  geom_col(width = 0.66, color = "#FCFCFA", linewidth = 0.3) +
  geom_text(
    aes(label = lbl),
    position = position_stack(vjust = 0.5),
    size = 3.0,
    fontface = "bold",
    color = ifelse(
      leg_plot_df$instrument_tier %in% c(
        "Törvényjavaslat / OGY-előterjesztés (Parlament)",
        "Kormányrendelet (Magyar Közlöny)"
      ),
      "#0F172A",
      "#FFFFFF"
    )
  ) +
  scale_fill_manual(
    values = c(
      "Törvényjavaslat / OGY-előterjesztés (Parlament)" = "#FDE725",
      "Kormányrendelet (Magyar Közlöny)" = "#5EC962",
      "Nyilvános Korm. határozat / utasítás (1000-es / feladat)" = "#21918C",
      "Belső jegyzőkönyvi állásfoglalás / jelentés / mandátum" = "#3B528B",
      "Zárt (2000/3000-es) határozat vagy minősített ügy" = "#DC2626"
    ),
    breaks = rev(tier_levels),
    name = "Döntés jogi formája:"
  ) +
  scale_x_continuous(labels = function(x) paste0(x, "%"), expand = expansion(mult = c(0, 0.02))) +
  labs(
    title = sprintf("A) A %s napirendi blokk jogforrási szerkezete", format(sum(leg_df$count), big.mark = " ")),
    subtitle = "A napirend 61,4%-a a Közlönyben meg nem jelenő belső állásfoglalás vagy jelentés",
    x = "Megoszlás a napirendi pontok között (%)",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(ncol = 1))

closed_min_order <- closed_tarca %>%
  group_by(ministry) %>%
  summarise(tot = sum(count), .groups = "drop") %>%
  arrange(tot) %>%
  pull(ministry)

closed_tot_lbl <- closed_tarca %>%
  group_by(ministry) %>%
  summarise(tot = sum(count), .groups = "drop") %>%
  mutate(ministry = factor(ministry, levels = closed_min_order))

closed_tarca_p <- closed_tarca %>%
  mutate(
    ministry = factor(ministry, levels = closed_min_order),
    subcategory = factor(
      subcategory,
      levels = c(
        "Minősített / nemzetbiztonsági napirend",
        "2000-es nem nyilvános Korm. határozat",
        "3000-es zárt Korm. határozat"
      )
    )
  )

p5b_bl <- ggplot(closed_tarca_p, aes(x = count, y = ministry, fill = subcategory)) +
  geom_col(width = 0.68, color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = closed_tot_lbl,
    aes(x = tot + 0.35, y = ministry, label = paste0(tot, " ügy")),
    inherit.aes = FALSE,
    hjust = 0,
    size = 3.0,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_manual(
    values = c(
      "3000-es zárt Korm. határozat" = "#DC2626",
      "2000-es nem nyilvános Korm. határozat" = "#F59E0B",
      "Minősített / nemzetbiztonsági napirend" = "#440154"
    ),
    breaks = c(
      "3000-es zárt Korm. határozat",
      "2000-es nem nyilvános Korm. határozat",
      "Minősített / nemzetbiztonsági napirend"
    ),
    name = "Zárt / titkos kategória:"
  ) +
  scale_x_continuous(breaks = seq(0, 14, 2), limits = c(0, 15.5), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Zárt (2000/3000-es) és minősített ügyek tárcánként",
    subtitle = "KIM és BM: nemzetbiztonság | NFM és NGM: 3000-es vagyoni/banki ügyek",
    x = "Érintett zárt / minősített napirendi pontok száma",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(ncol = 1))

# Jobb panel: A 29 zárt / minősített ügy kronologikus katalógus-idővonala (ütközésmentes sávokban!)
closed_timeline <- closed_list %>%
  mutate(
    date_d = as.Date(date),
    ministry_f = factor(primary_ministry, levels = closed_min_order),
    subcat_f = factor(
      subcategory,
      levels = c(
        "3000-es zárt Korm. határozat",
        "2000-es nem nyilvános Korm. határozat",
        "Minősített / nemzetbiztonsági napirend"
      )
    )
  )

# Y-szintek sorrendje alulról felfelé: VM(1), ME/TNM(2), NGM(3), HM(4), KÜM(5), NEFMI/EMMI(6), NFM(7), BM(8), KIM(9)
callouts_5b <- tibble::tribble(
  ~date_d, ~ministry_f, ~lbl, ~box_date, ~box_y_offset, ~hj,
  as.Date("2010-08-11"), "BM", "2239/2005: TEK létrehozása\nés terrorfelderítés", as.Date("2010-09-10"), -0.50, 0,
  as.Date("2011-08-31"), "KIM", "Nemzetbiztonsági\nKabinet felállítása", as.Date("2011-07-25"), 0.50, 1,
  as.Date("2011-12-14"), "KIM", "2016/2011: Nem pályázati\nhatáron túli támogatások", as.Date("2012-01-15"), 0.50, 0,
  as.Date("2011-11-30"), "NFM", "3004/2011: Állami\nműkincsvásárlások", as.Date("2011-10-20"), -0.46, 1,
  as.Date("2012-12-12"), "NFM", "3000-es hat.: E.ON\ngázüzletág megvásárlása", as.Date("2012-11-05"), 0.48, 1,
  as.Date("2012-12-12"), "NEFMI/EMMI", "Szakellátó kórházak\nátvétele (minősített)", as.Date("2012-11-05"), -0.48, 1,
  as.Date("2012-04-25"), "HM", "2186/2008: Afganisztáni\nISAF katonai misszió", as.Date("2012-03-20"), 0.46, 1,
  as.Date("2012-10-17"), "NGM", "3011/2012: Richter-kötvény\nrefinanszírozása", as.Date("2012-08-25"), -0.46, 1,
  as.Date("2012-11-14"), "NGM", "Audi szakképzés\n(minősített)", as.Date("2012-10-20"), 0.48, 1,
  as.Date("2012-11-14"), "ME / TNM", "3012/2012: Banki\ntőkeemelés", as.Date("2012-10-15"), -0.48, 1
) %>%
  mutate(ministry_f = factor(ministry_f, levels = closed_min_order))

p5b_right <- ggplot(closed_timeline, aes(x = date_d, y = ministry_f)) +
  geom_hline(yintercept = seq_along(closed_min_order), color = "#E2E8F0", linewidth = 0.4, linetype = "dotted") +
  geom_segment(
    data = callouts_5b,
    aes(
      x = date_d,
      y = as.numeric(ministry_f),
      xend = box_date,
      yend = as.numeric(ministry_f) + box_y_offset
    ),
    inherit.aes = FALSE,
    color = "#64748B",
    linewidth = 0.38
  ) +
  geom_point(
    aes(fill = subcat_f, shape = subcat_f),
    size = 3.9,
    color = "#0F172A",
    stroke = 0.55,
    alpha = 0.94
  ) +
  geom_label(
    data = callouts_5b,
    aes(
      x = box_date,
      y = as.numeric(ministry_f) + box_y_offset,
      label = lbl,
      hjust = hj
    ),
    inherit.aes = FALSE,
    size = 2.60,
    lineheight = 0.92,
    fontface = "bold",
    fill = "#FFFFFF",
    color = "#0F172A",
    label.size = 0.22,
    label.padding = unit(0.16, "lines")
  ) +
  scale_fill_manual(
    values = c(
      "3000-es zárt Korm. határozat" = "#DC2626",
      "2000-es nem nyilvános Korm. határozat" = "#F59E0B",
      "Minősített / nemzetbiztonsági napirend" = "#440154"
    ),
    guide = "none"
  ) +
  scale_shape_manual(
    values = c(
      "3000-es zárt Korm. határozat" = 23,
      "2000-es nem nyilvános Korm. határozat" = 21,
      "Minősített / nemzetbiztonsági napirend" = 22
    ),
    guide = "none"
  ) +
  scale_x_date(
    date_breaks = "4 months",
    date_labels = "%Y.%m.",
    limits = c(as.Date("2010-05-15"), as.Date("2013-04-01"))
  ) +
  scale_y_discrete(limits = closed_min_order, drop = FALSE, expand = expansion(add = c(0.85, 0.85))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "C) A 29 zárt (2000/3000-es) és minősített ügy idővonala",
    subtitle = "Rombusz: 3000-es határozat | Kör: 2000-es határozat | Négyzet: minősített / NB",
    x = "Kormányülés időpontja (2010–2012)",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A")
  )

fig_5b <- ((p5b_tl / p5b_bl) | p5b_right) +
  plot_layout(widths = c(1.02, 1.22)) +
  plot_annotation(
    title = "A nyilvánosság rétegei: Magyar Közlöny vs. belső döntések és zárt ('2000/3000-es') határozatok",
    subtitle = "Míg a törvényjavaslatok és rendeletek a napirend 19,3%-át tették ki, a stratégiai műkincs-, bank-, Richter- és E.ON-ügyletek 3000-es zárt határozatokban dőltek el",
    caption = sprintf("Forrás: Kormányülések összefoglalói (2010–2012, 126 ülés, %s napirendi blokk; %s). A 'Natura 2000' hivatkozások kiszűrve.", format(sum(leg_df$count), big.mark = " "), ifelse(grepl("v2", elemzes_dir), "v2 AI-lektorált OCR", "v1 eredeti OCR")),
    theme = base_editorial_theme(11.0)
  )

save_both(fig_5b, "fig_5b_zart_hatarozatok_es_jogforrasok", 15.8, 9.4)

# ==============================================================================
# 16. ÁBRA (5C): 'NAPIREND ELŐTT' – SZÓBELI MINISZTERI TÁJÉKOZTATÓK VILÁGA
# ==============================================================================
pre_tl <- read.csv(file.path(elemzes_dir, "stat_5c_napirend_elott_idovonal.csv"), stringsAsFactors = FALSE)
pre_spk <- read.csv(file.path(elemzes_dir, "stat_5c_napirend_elott_szereplok.csv"), stringsAsFactors = FALSE)

spk_order <- pre_spk %>%
  group_by(speaker) %>%
  summarise(tot = sum(count), .groups = "drop") %>%
  arrange(tot) %>%
  pull(speaker)

spk_tot_df <- pre_spk %>%
  group_by(speaker) %>%
  summarise(tot = sum(count), .groups = "drop") %>%
  mutate(speaker = factor(speaker, levels = spk_order))

theme_levels_5c <- c(
  "Belbiztonság, katasztrófavédelem és rendvédelem",
  "Alkotmányozás, politikai stratégia és konzultáció",
  "EU-elnökség, külpolitika és nemzetközi sajtó",
  "Kormányzati munkarend és intézményi ügyek",
  "Makrogazdaság, IMF, árfolyam és bankok"
)

pre_spk_p <- pre_spk %>%
  mutate(
    speaker = factor(speaker, levels = spk_order),
    theme = factor(theme, levels = theme_levels_5c)
  )

p5c_top_left <- ggplot(pre_spk_p, aes(x = count, y = speaker, fill = theme)) +
  geom_col(width = 0.70, color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = spk_tot_df,
    aes(x = tot + 0.9, y = speaker, label = paste0(tot, " alkalom")),
    inherit.aes = FALSE,
    hjust = 0,
    size = 3.0,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_viridis_d(
    option = "D",
    begin = 0.12,
    end = 0.92,
    breaks = rev(theme_levels_5c),
    name = "Szóbeli tájékoztató témája:"
  ) +
  scale_x_continuous(limits = c(0, 66), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Kik vették át a szót 'Napirend előtt', és milyen témában?",
    subtitle = "Matolcsy György (54) és Orbán Viktor (51) uralta az írásos előterjesztés nélküli nyitányokat",
    x = "Napirend előtti szóbeli megszólalások száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(fill = guide_legend(ncol = 1))

pre_yr <- pre_tl %>%
  group_by(year) %>%
  summarise(
    meetings = n(),
    with_pre = sum(has_preagenda),
    pct = mean(has_preagenda) * 100,
    .groups = "drop"
  ) %>%
  mutate(lbl = sprintf("%d/%d ülés\n(%.1f%%)", with_pre, meetings, pct))

p5c_top_right <- ggplot(pre_yr, aes(x = factor(year), y = pct, fill = factor(year))) +
  geom_col(width = 0.56, color = "#0F172A", linewidth = 0.35) +
  geom_text(
    aes(y = pct + 7.2, label = lbl),
    size = 3.15,
    fontface = "bold",
    color = "#0F172A",
    lineheight = 0.92
  ) +
  scale_fill_viridis_d(option = "D", begin = 0.25, end = 0.80, guide = "none") +
  scale_y_continuous(
    breaks = c(0, 25, 50, 75, 100),
    labels = function(x) paste0(x, "%"),
    limits = c(0, 105),
    expand = expansion(mult = c(0, 0.02))
  ) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Ülések aránya 'Napirend előtt' blokkal",
    subtitle = "69/126 ülésen (54,8%) zajlott szóbeli nyitány",
    x = "Év",
    y = "Ülések aránya (%)"
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.grid.major.x = element_blank(),
    axis.text.x = element_text(face = "bold", size = 10.5, color = "#0F172A")
  )

pre_tl_p <- pre_tl %>%
  mutate(date_d = as.Date(date))

pre_callouts <- tibble::tribble(
  ~date_d, ~box_date, ~target_y, ~lbl, ~hj,
  as.Date("2010-07-20"), as.Date("2010-06-05"), 2350, "2010.07.20.: IMF-tárgyalások\nfelfüggesztése és piaci reakciók", 0,
  as.Date("2010-08-11"), as.Date("2010-08-22"), 1280, "2010.08.11.: Schmitt Pál államfő\nszemélyes köszöntője", 0,
  as.Date("2011-02-23"), as.Date("2011-01-08"), 2700, "2011.02.23.: Művész utcai stratégiai\nülés és Széll Kálmán Terv", 0,
  as.Date("2011-05-31"), as.Date("2011-05-12"), 1750, "2011.05.31.: Devizahiteles csomag\nés Bankszövetség-alku", 0,
  as.Date("2011-11-30"), as.Date("2011-11-08"), 3550, "2011.11.30.: Forintárfolyam, leminősítés\nés 60 Mrd Ft makropénzügyi helyzetkép", 1,
  as.Date("2012-09-26"), as.Date("2012-09-05"), 3100, "2012.09–11.: IMF-feltételek, adócsomag\nés 3012/2012 banki tőkeemelés", 1
) %>%
  left_join(pre_tl_p %>% select(date_d, actual_y = char_length), by = "date_d") %>%
  mutate(y0 = ifelse(!is.na(actual_y) & actual_y > 0, actual_y, 900))

p5c_bottom <- ggplot(pre_tl_p, aes(x = date_d, y = char_length)) +
  geom_segment(aes(xend = date_d, y = 0, yend = char_length, color = factor(pmin(interventions_count, 4))), linewidth = 1.35) +
  geom_point(
    data = pre_tl_p %>% filter(has_preagenda == 1),
    aes(fill = factor(pmin(interventions_count, 4))),
    shape = 21,
    size = 2.6,
    color = "#0F172A",
    stroke = 0.35
  ) +
  geom_segment(
    data = pre_callouts,
    aes(x = date_d, y = y0, xend = box_date, yend = target_y),
    inherit.aes = FALSE,
    color = "#475569",
    linewidth = 0.38
  ) +
  geom_label(
    data = pre_callouts,
    aes(x = box_date, y = target_y, label = lbl, hjust = hj),
    inherit.aes = FALSE,
    size = 2.65,
    lineheight = 0.92,
    fontface = "bold",
    fill = "#FFFFFF",
    color = "#0F172A",
    label.size = 0.22,
    label.padding = unit(0.16, "lines")
  ) +
  scale_color_viridis_d(
    option = "C",
    begin = 0.15,
    end = 0.88,
    labels = c("0" = "Nem volt", "1" = "1 felszólaló", "2" = "2 felszólaló", "3" = "3 felszólaló", "4" = "4+ felszólaló"),
    name = "Napirend előtti felszólalók száma:"
  ) +
  scale_fill_viridis_d(option = "C", begin = 0.15, end = 0.88, guide = "none") +
  scale_x_date(date_breaks = "3 months", date_labels = "%Y.%m.", limits = c(as.Date("2010-05-20"), as.Date("2013-01-15"))) +
  scale_y_continuous(labels = label_number(big.mark = " "), limits = c(0, 4100), expand = expansion(mult = c(0, 0.03))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "C) A 'Napirend előtt' szakaszok terjedelme és csúcspontjai a 126 kormányülés idővonalán",
    subtitle = "A legélesebb válságpillanatokban (IMF-szakítás, CHF-árfolyamcsúcs, leminősítések) írásos előterjesztés nélkül itt tájékoztatták a kabinetet",
    x = "Kormányülés dátuma (2010. május – 2012. december)",
    y = "Terjedelem (karakter)"
  ) +
  base_editorial_theme(10.1) +
  theme(legend.position = "bottom")

fig_5c <- ((p5c_top_left | p5c_top_right) + plot_layout(widths = c(1.68, 0.82))) / p5c_bottom +
  plot_layout(heights = c(1.12, 1.0)) +
  plot_annotation(
    title = "Írásos előterjesztés nélkül: a 'Napirend előtt' elhangzó szóbeli tájékoztatók világa (2010–2012)",
    subtitle = "A kormányülések több mint felén (69/126 ülés) szóbeli politikai-makrogazdasági helyzetértékeléssel indult a munka – kétharmadrészt pénzügyi és devizapiaci témákban",
    caption = "Forrás: Kormányülések összefoglalói (2010–2012, 126 ülés) – a jegyzőkönyvek 1. napirendi pontját megelőző 'Napirend előtt' fejezeteinek szövegbányászata (166 szóbeli megszólalás).",
    theme = base_editorial_theme(11.0)
  )

save_both(fig_5c, "fig_5c_napirend_elott", 15.6, 9.4)

# ==============================================================================
# 17. ÁBRA (5D): MILLIÁRDOK A KORMÁNYÜLÉSEKEN – FORINTÖSSZEGEK SZÖVEGBÁNYÁSZATA
# ==============================================================================
bud_items <- read.csv(file.path(elemzes_dir, "stat_5d_penzosszegek_egyedi.csv"), stringsAsFactors = FALSE)
bud_min <- read.csv(file.path(elemzes_dir, "stat_5d_penzosszegek_tarca.csv"), stringsAsFactors = FALSE)
bud_dom <- read.csv(file.path(elemzes_dir, "stat_5d_penzosszegek_szakterulet.csv"), stringsAsFactors = FALSE)

min_order_5d <- bud_min %>%
  arrange(monetized_items_count, operational_sum_bn_huf) %>%
  pull(ministry)

bud_items_p <- bud_items %>%
  mutate(
    primary_ministry = factor(primary_ministry, levels = min_order_5d),
    is_macro_lbl = ifelse(headline_m_huf > 100000, "Makroköltségvetési keret (>100 Mrd Ft)", "Operatív / ágazati döntés (≤100 Mrd Ft)")
  )

bud_min_lbl <- bud_min %>%
  mutate(
    primary_ministry = factor(ministry, levels = min_order_5d),
    med_str = ifelse(
      median_m_huf >= 1000,
      sprintf("%.1f Mrd", median_m_huf / 1000),
      sprintf("%.0f M", median_m_huf)
    ),
    lbl = sprintf("n=%d | med.: %s Ft", monetized_items_count, med_str)
  )

violin_mins_5d <- bud_min %>% filter(monetized_items_count >= 3) %>% pull(ministry)

p5d_left <- ggplot(bud_items_p, aes(x = headline_m_huf, y = primary_ministry)) +
  geom_vline(xintercept = 1000, linetype = "dotted", color = "#64748B", linewidth = 0.4) +
  geom_vline(xintercept = 100000, linetype = "dashed", color = "#DC2626", linewidth = 0.5) +
  geom_violin(
    data = bud_items_p %>% filter(primary_ministry %in% violin_mins_5d),
    aes(fill = primary_ministry),
    trim = TRUE,
    alpha = 0.65,
    color = "#1E293B",
    linewidth = 0.35,
    scale = "width",
    width = 0.70
  ) +
  geom_boxplot(
    data = bud_items_p %>% filter(primary_ministry %in% violin_mins_5d),
    width = 0.18,
    outlier.shape = NA,
    fill = "#FFFFFF",
    color = "#0F172A",
    alpha = 0.90,
    linewidth = 0.4
  ) +
  ggbeeswarm::geom_quasirandom(
    aes(shape = is_macro_lbl),
    orientation = "y",
    size = 2.3,
    alpha = 0.88,
    color = "#0F172A",
    fill = "#FDE725",
    width = 0.20
  ) +
  geom_text(
    data = bud_min_lbl,
    aes(x = 1350000, y = primary_ministry, label = lbl),
    inherit.aes = FALSE,
    hjust = 0,
    size = 2.85,
    fontface = "bold",
    color = "#1E293B"
  ) +
  annotate(
    "text", x = 100000, y = length(min_order_5d) + 0.52,
    label = "100 Mrd Ft (makrohatár)", color = "#DC2626", size = 2.75, fontface = "bold", hjust = 0.5
  ) +
  scale_fill_viridis_d(option = "D", begin = 0.15, end = 0.88, guide = "none") +
  scale_shape_manual(
    values = c(
      "Operatív / ágazati döntés (≤100 Mrd Ft)" = 21,
      "Makroköltségvetési keret (>100 Mrd Ft)" = 24
    ),
    name = "Tétel léptéke:"
  ) +
  scale_x_log10(
    breaks = c(10, 100, 1000, 10000, 100000, 1000000),
    labels = c("10 M", "100 M", "1 Mrd", "10 Mrd", "100 Mrd", "1000 Mrd"),
    limits = c(0.4, 380000000)
  ) +
  scale_y_discrete(limits = min_order_5d, drop = FALSE, expand = expansion(add = c(0.55, 0.78))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Forintösszegek eloszlása tárcánként (log10 skála)",
    subtitle = "Hegedűdiagram + medián (NGM medián: 25,8 Mrd Ft; KIM/EMMI: ~0,9 Mrd Ft)",
    x = "Napirendi pont vezető összege (log10 skála, Ft)",
    y = NULL
  ) +
  base_editorial_theme(10.1) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0F172A"),
    axis.text.x = element_text(size = 8.4),
    legend.position = "bottom",
    legend.justification = c(0, 0.5)
  ) +
  guides(shape = guide_legend(ncol = 1))

dom_agg <- bud_dom %>%
  group_by(domain) %>%
  summarise(
    op_bn = sum(operational_sum_bn_huf),
    op_cnt = sum(operational_items_count),
    .groups = "drop"
  ) %>%
  arrange(op_bn)

dom_levels_5d <- dom_agg$domain
dom_agg <- dom_agg %>%
  mutate(
    domain = factor(domain, levels = dom_levels_5d),
    lbl = sprintf("%.1f Mrd Ft (%d tétel)", op_bn, op_cnt)
  )

p5d_rt <- ggplot(dom_agg, aes(x = op_bn, y = domain, fill = op_bn)) +
  geom_col(width = 0.68, color = "#0F172A", linewidth = 0.25) +
  geom_text(
    aes(x = op_bn + 7, y = domain, label = lbl),
    hjust = 0,
    size = 2.9,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_viridis_c(option = "D", begin = 0.20, end = 0.90, guide = "none") +
  scale_x_continuous(limits = c(0, 535), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Operatív forrásdöntések szakterületenként (≤100 Mrd Ft/pont)",
    subtitle = "Az 54 egyedi operatív tétel összege 613,0 Mrd Ft (a makrokereteken felül)",
    x = "Összesített operatív összeg (milliárd Ft)",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", size = 8.9, color = "#0F172A")
  )

top_concrete <- tibble::tribble(
  ~item_lbl, ~bn_huf, ~tier,
  "Új Széchenyi Terv / EU-társfinanszírozási igény (2011.09., NFM)", 750.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "2012. évi költségvetési kiadáscsökkentési cél (2011.09., NGM)", 625.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "Közösségi közlekedési vállalatok adósságátvállalása (2011.03., NGM)", 578.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "Széll Kálmán Terv egyenlegjavító hatása (2011.10., NGM)", 550.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "Állami nyugdíjrendszer éves deficitje (2010.10., ME/NGM)", 360.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "Kilakoltatási moratórium / nem teljesítő hitelek (2011.03., KIM)", 125.0, "Makroköltségvetési keret (>100 Mrd Ft)",
  "Egészségbiztosítási Alap hiányrendezése (2010.10., NGM)", 100.0, "Operatív / ágazati döntés (≤100 Mrd Ft)",
  "Fővárosi közösségi közlekedés (BKV) finanszírozása (2012.07., NGM)", 45.0, "Operatív / ágazati döntés (≤100 Mrd Ft)",
  "Nemzeti Kutatási és Innovációs Alap kerete (2011.01., NGM)", 44.0, "Operatív / ágazati döntés (≤100 Mrd Ft)",
  "MÁV Zrt. működési támogatása és konszolidációja (2010.09., NFM)", 38.0, "Operatív / ágazati döntés (≤100 Mrd Ft)"
) %>%
  mutate(item_lbl = factor(item_lbl, levels = rev(item_lbl)))

p5d_rb <- ggplot(top_concrete, aes(x = bn_huf, y = item_lbl, fill = tier)) +
  geom_col(width = 0.68, color = "#0F172A", linewidth = 0.25) +
  geom_text(
    aes(x = bn_huf + 14, y = item_lbl, label = sprintf("%.0f Mrd Ft", bn_huf)),
    hjust = 0,
    size = 2.85,
    fontface = "bold",
    color = "#0F172A"
  ) +
  scale_fill_manual(
    values = c(
      "Makroköltségvetési keret (>100 Mrd Ft)" = "#3B528B",
      "Operatív / ágazati döntés (≤100 Mrd Ft)" = "#5EC962"
    ),
    guide = "none"
  ) +
  scale_x_continuous(limits = c(0, 910), expand = expansion(mult = c(0, 0.02))) +
  coord_cartesian(clip = "off") +
  labs(
    title = "C) A 10 legnagyobb jegyzőkönyvben rögzített forintösszeg",
    subtitle = "Kék: makroköltségvetési / adósságkeret | Zöld: egyedi ágazati tétel",
    x = "Jegyzőkönyvben szereplő összeg (milliárd Ft)",
    y = NULL
  ) +
  base_editorial_theme(9.8) +
  theme(
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(size = 8.4, color = "#0F172A")
  )

fig_5d <- (p5d_left | (p5d_rt / p5d_rb)) +
  plot_layout(widths = c(1.10, 1.12)) +
  plot_annotation(
    title = "Milliárdok a zárt ajtók mögött: a jegyzőkönyvekben szereplő forintösszegek szövegbányászata",
    subtitle = sprintf("%d számszerűsített napirendi blokk az 50 millió Ft-os átcsoportosításoktól az 578 Mrd Ft-os közlekedési adósságátvállalásig és a 750 Mrd Ft-os EU-keretig", nrow(bud_items)),
    caption = "Forrás: Kormányülések összefoglalói (2010–2012, 126 ülés) – 'millió Ft' és 'milliárd Ft / Mrd Ft' kifejezések szövegbányászata (deviza- és létszámadatok kiszűrve).",
    theme = base_editorial_theme(11.0)
  )

save_both(fig_5d, "fig_5d_penzosszegek_milliardok", 16.0, 8.8)
