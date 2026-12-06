#!/usr/bin/env Rscript
# Extremitások, jelenlét és helyettesítések, nem-kormánytag résztvevők és adófizetői bérköltség (ggplot2 + viridis)
# Generált ábrák (PNG + SVG):
#   - fig_4a_jelenlet_es_helyettesites.{png,svg}
#   - fig_4b_nem_kormanytag_jelenlevok.{png,svg}
#   - fig_4c_adofizetoi_koltseg.{png,svg}
#   - fig_4d_extremitasok_es_visszatero_ugyek.{png,svg}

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

base_editorial_theme <- function(base_size = 10.8) {
  theme_minimal(base_size = base_size, base_family = "sans") +
    theme(
      plot.title.position = "plot",
      plot.caption.position = "plot",
      plot.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.background = element_rect(fill = "#FCFCFA", color = NA),
      panel.grid.minor = element_blank(),
      panel.grid.major = element_line(color = "#E5E7EB", linewidth = 0.35),
      plot.title = element_text(face = "bold", size = base_size + 2.6, color = "#0F172A", margin = margin(b = 3)),
      plot.subtitle = element_text(size = base_size - 0.5, color = "#475569", margin = margin(b = 9)),
      plot.caption = element_text(size = base_size - 2, color = "#64748B", hjust = 0, margin = margin(t = 10)),
      axis.title = element_text(face = "bold", size = base_size - 0.6, color = "#1E293B"),
      axis.text = element_text(size = base_size - 1.0, color = "#334155"),
      legend.title = element_text(face = "bold", size = base_size - 1.1, color = "#1E293B"),
      legend.text = element_text(size = base_size - 1.4, color = "#334155"),
      legend.box.just = "left",
      plot.margin = margin(12, 22, 10, 12)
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
# 10. ÁBRA (4A): KORMÁNYTAGOK JELENLÉTE, HIÁNYZÁSAI ÉS HELYETTESÍTÉSI HÁLÓJA
# ==============================================================================
min_att <- read.csv(file.path(elemzes_dir, "stat_4a_miniszteri_jelenlet.csv"), stringsAsFactors = FALSE)
sub_mat <- read.csv(file.path(elemzes_dir, "stat_4a_helyettesitesek_matrix.csv"), stringsAsFactors = FALSE)
ules_cost <- read.csv(file.path(elemzes_dir, "stat_4c_ules_koltseg.csv"), stringsAsFactors = FALSE)

min_order <- min_att %>%
  arrange(attendance_pct, present_total) %>%
  pull(short_label)

att_long <- min_att %>%
  transmute(
    short_label = factor(short_label, levels = min_order),
    active_meetings = active_meetings,
    attendance_pct = attendance_pct,
    `Teljes ülésen jelen` = present_full / active_meetings * 100,
    `Részidőben jelen` = present_partial / active_meetings * 100,
    `Távol (államtitkár pótolta)` = absent_substituted / active_meetings * 100,
    `Távol (helyettes nélkül)` = absent_unsubstituted / active_meetings * 100
  ) %>%
  pivot_longer(
    cols = c(
      "Teljes ülésen jelen",
      "Részidőben jelen",
      "Távol (államtitkár pótolta)",
      "Távol (helyettes nélkül)"
    ),
    names_to = "status",
    values_to = "pct"
  ) %>%
  mutate(
    status = factor(
      status,
      levels = c(
        "Távol (helyettes nélkül)",
        "Távol (államtitkár pótolta)",
        "Részidőben jelen",
        "Teljes ülésen jelen"
      )
    )
  )

label_df_4a <- min_att %>%
  mutate(
    short_label = factor(short_label, levels = min_order),
    lbl = sprintf("%.1f%% (%d/%d)", attendance_pct, present_total, active_meetings)
  )

p4a_left <- ggplot(att_long, aes(x = pct, y = short_label, fill = status)) +
  geom_col(width = 0.72, color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = label_df_4a,
    aes(x = 101.8, y = short_label, label = lbl),
    inherit.aes = FALSE,
    hjust = 0,
    size = 3.0,
    fontface = "bold",
    color = "#1E293B"
  ) +
  scale_fill_manual(
    values = c(
      "Teljes ülésen jelen" = "#21918C",
      "Részidőben jelen" = "#5EC962",
      "Távol (államtitkár pótolta)" = "#FDE725",
      "Távol (helyettes nélkül)" = "#440154"
    ),
    breaks = c(
      "Teljes ülésen jelen",
      "Részidőben jelen",
      "Távol (államtitkár pótolta)",
      "Távol (helyettes nélkül)"
    ),
    name = "Státusz"
  ) +
  scale_x_continuous(
    limits = c(0, 134),
    breaks = c(0, 25, 50, 75, 100),
    labels = function(x) paste0(x, "%"),
    expand = c(0, 0)
  ) +
  scale_y_discrete(limits = min_order, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Jelenléti fegyelem és hiányzások aránya",
    subtitle = "A hivatali idő alatti ülések százalékában (jobbra: jelenlét / aktív ülések)",
    x = "Megoszlás a hivatali idő ülésein (%)",
    y = NULL
  ) +
  base_editorial_theme(10.3) +
  theme(
    panel.grid.major.y = element_blank(),
    legend.position = "bottom"
  ) +
  guides(fill = guide_legend(nrow = 2, byrow = TRUE))

top_subs <- sub_mat %>%
  filter(total_substitutions >= 2) %>%
  mutate(
    min_short = sub(" –.*$", "", minister_label),
    pair_label = paste0(substitute_name, " \u2192 ", min_short, " (", ministry, ")")
  ) %>%
  arrange(total_substitutions, full_substitutions)

pair_levels <- top_subs$pair_label
subs_long <- top_subs %>%
  select(pair_label, total_substitutions, full_substitutions, partial_substitutions) %>%
  pivot_longer(
    cols = c("full_substitutions", "partial_substitutions"),
    names_to = "sub_type",
    values_to = "cnt"
  ) %>%
  mutate(
    pair_label = factor(pair_label, levels = pair_levels),
    sub_type = factor(
      ifelse(sub_type == "full_substitutions", "Teljes ülésen pótolta", "Ülés közben váltotta"),
      levels = c("Ülés közben váltotta", "Teljes ülésen pótolta")
    )
  )

p4a_right <- ggplot(subs_long, aes(x = cnt, y = pair_label, fill = sub_type)) +
  geom_col(width = 0.72, color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = top_subs %>% mutate(pair_label = factor(pair_label, levels = pair_levels)),
    aes(x = total_substitutions + 0.7, y = pair_label, label = paste0(total_substitutions, "×")),
    inherit.aes = FALSE,
    hjust = 0,
    size = 3.05,
    fontface = "bold",
    color = "#0F172A"
  ) +
  scale_fill_manual(
    values = c(
      "Teljes ülésen pótolta" = "#3B528B",
      "Ülés közben váltotta" = "#5EC962"
    ),
    breaks = c("Teljes ülésen pótolta", "Ülés közben váltotta"),
    name = "Mód"
  ) +
  scale_x_continuous(limits = c(0, max(top_subs$total_substitutions) + 6.5), expand = c(0, 0)) +
  scale_y_discrete(limits = pair_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Kik és hányszor helyettesítették a minisztereket?",
    subtitle = "Államtitkár \u2192 helyettesített miniszter párok (legalább 2 alkalommal)",
    x = "Helyettesítési alkalmak száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.3) +
  theme(
    panel.grid.major.y = element_blank(),
    legend.position = "bottom"
  )

ules_cost$start_date_d <- as.Date(ules_cost$start_date)

p4a_bottom <- ggplot(ules_cost, aes(x = start_date_d, y = ministers_absent, color = ministers_absent)) +
  geom_segment(aes(xend = start_date_d, y = 0, yend = ministers_absent), linewidth = 1.15) +
  geom_point(size = 2.4) +
  annotate(
    "text",
    x = as.Date("2011-07-25"), y = 8.15,
    label = "2011. júl. 25.: 7 miniszter szabadságon! (csak Orbán, Semjén és Martonyi volt jelen)",
    size = 3.0, fontface = "bold", color = "#0F172A", hjust = 0.45
  ) +
  annotate(
    "text",
    x = as.Date("2011-01-26"), y = 6.75,
    label = "2011. jan. 26.: 6 távol",
    size = 2.85, fontface = "bold", color = "#334155", hjust = 0.5
  ) +
  annotate(
    "text",
    x = as.Date("2010-08-11"), y = 5.75,
    label = "2010. aug. 11.: 5 távol (Schmitt Pál államfővel)",
    size = 2.85, color = "#334155", hjust = 0.25
  ) +
  scale_color_viridis_c(option = "viridis", direction = -1, end = 0.92, guide = "none") +
  scale_x_date(date_breaks = "3 months", date_labels = "%Y.%m.") +
  scale_y_continuous(breaks = seq(0, 8, 2), limits = c(0, 9.1)) +
  labs(
    title = "C) Hány kormánytag hiányzott egyszerre az egyes ülésekről? (2010–2012)",
    x = "Kormányülés dátuma",
    y = "Távol lévő miniszterek (fő)"
  ) +
  base_editorial_theme(10.2)

fig_4a <- ((p4a_left | p4a_right) + plot_layout(widths = c(1.08, 1.0))) / p4a_bottom +
  plot_layout(heights = c(2.25, 0.92)) +
  plot_annotation(
    title = "Jelenléti fegyelem, hiányzások és miniszterhelyettesítések a kormányüléseken (2010–2012)",
    subtitle = "Orbán Viktor mind a 126 ülésen végig jelen volt; legtöbbször Martonyi Jánost (Németh Zsolt, 42×) és Fazekas Sándort (6 különböző államtitkár) pótolták",
    caption = "Forrás: Kormányülések összefoglalói (kormany.hu), címlapi jelenléti ívek és lábjegyzetek kétlépcsős (200 DPI + 98 DPI) OCR-feldolgozása (n = 126 ülés).",
    theme = base_editorial_theme(11)
  )

save_both(fig_4a, "fig_4a_jelenlet_es_helyettesites", 16.2, 11.4)

# ==============================================================================
# 11. ÁBRA (4B): NEM KORMÁNYTAG JELENLÉVŐK ÉS KÜLSŐ MEGHÍVOTTAK
# ==============================================================================
non_min <- read.csv(file.path(elemzes_dir, "stat_4b_nem_kormanytagok.csv"), stringsAsFactors = FALSE)

cover_nm <- non_min %>%
  filter(source_type == "Címlapi jelenléti ív", meetings_count >= 2) %>%
  mutate(lbl = paste0(name, " – ", office)) %>%
  arrange(meetings_count)
cover_levels <- cover_nm$lbl
cover_nm$lbl <- factor(cover_nm$lbl, levels = cover_levels)

p4b_left <- ggplot(cover_nm, aes(x = meetings_count, y = lbl, fill = category)) +
  geom_col(width = 0.72) +
  geom_text(
    aes(label = paste0(meetings_count, " ülés")),
    hjust = -0.12, size = 2.95, fontface = "bold", color = "#1E293B"
  ) +
  scale_fill_manual(
    values = c(
      "Állandó kormányzati koordináció" = "#21918C",
      "Miniszterhelyettesítő államtitkár" = "#3B528B",
      "Kormánybiztos / miniszterelnöki megbízott" = "#5EC962"
    ),
    labels = c(
      "Állandó kormányzati koordináció" = "Állandó koordináció",
      "Miniszterhelyettesítő államtitkár" = "Miniszterhelyettesítő államtitkár",
      "Kormánybiztos / miniszterelnöki megbízott" = "Kormánybiztos"
    ),
    name = "Szerepkör"
  ) +
  scale_x_continuous(limits = c(0, max(cover_nm$meetings_count) + 22), expand = c(0, 0)) +
  scale_y_discrete(limits = cover_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Nem kormánytagok a címlapi „Jelen voltak” íven",
    subtitle = "Állandó koordinációs államtitkárok, szóvivők és miniszterhelyettesítők (min. 2 ülés)",
    x = "Részvétel kormányüléseken (db)",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(panel.grid.major.y = element_blank(), legend.position = "bottom", legend.justification = c(1, 0.5)) +
  guides(fill = guide_legend(nrow = 2, byrow = TRUE))

# Jobb panel: Minden közjogi méltóság / hatósági elnök / főpolgármester / kormánybiztos + top szakállamtitkárok
special_cover <- non_min %>%
  filter(
    source_type == "Címlapi jelenléti ív",
    category %in% c("Közjogi méltóság / független vezető", "Önkormányzati / kamara / sportvezető") |
      name %in% c("Bakondi György", "Papcsák Ferenc")
  )

body_guests_all <- bind_rows(
  non_min %>% filter(source_type == "Napirendi ponthoz meghívott"),
  special_cover
) %>%
  group_by(name) %>%
  summarise(
    office = first(office),
    category = first(category),
    meetings_count = max(meetings_count),
    mentions_count = sum(mentions_count),
    .groups = "drop"
  ) %>%
  mutate(
    cat_prio = ifelse(category == "Közjogi méltóság / független vezető", 3,
               ifelse(category == "Önkormányzati / kamara / sportvezető", 2,
               ifelse(category == "Kormánybiztos / miniszterelnöki megbízott", 1, 0)))
  ) %>%
  filter(cat_prio > 0 | meetings_count >= 3) %>%
  arrange(meetings_count, cat_prio, mentions_count) %>%
  tail(27)

body_guests_all <- body_guests_all %>%
  mutate(
    office_short = sub("az új nemzeti közgyűjteményi épületegyüttesért \\(Múzeumi Negyed\\) felelős kormánybiztos", "Múzeumi Negyed kormánybiztos", office),
    office_short = sub("gazdasági tanácsadók / MKIK elnöke \\(2010-es gazdasági akcióterv\\)", "gazdasági tanácsadók / MKIK elnöke", office_short),
    lbl_raw = paste0(name, " – ", office_short)
  )

bg_levels <- body_guests_all$lbl_raw
body_guests_all$lbl <- factor(bg_levels, levels = bg_levels)

p4b_right <- ggplot(body_guests_all, aes(x = meetings_count, y = lbl, color = category)) +
  geom_segment(aes(x = 0, xend = meetings_count, yend = lbl), linewidth = 1.35) +
  geom_point(size = 3.5) +
  geom_text(
    aes(label = ifelse(mentions_count > meetings_count,
                       paste0(meetings_count, " ülés (", mentions_count, " pont)"),
                       paste0(meetings_count, " ülés"))),
    hjust = -0.14, size = 2.9, fontface = "bold", color = "#1E293B", show.legend = FALSE
  ) +
  scale_color_manual(
    values = c(
      "Közjogi méltóság / független vezető" = "#440154",
      "Önkormányzati / kamara / sportvezető" = "#E69F00",
      "Kormánybiztos / miniszterelnöki megbízott" = "#21918C",
      "Szakállamtitkár (napirendi meghívott)" = "#5EC962"
    ),
    labels = c(
      "Közjogi méltóság / független vezető" = "Közjogi méltóság / elnök",
      "Önkormányzati / kamara / sportvezető" = "Főpolgármester / kamara / MOB",
      "Kormánybiztos / miniszterelnöki megbízott" = "Kormánybiztos / megbízott",
      "Szakállamtitkár (napirendi meghívott)" = "Szakállamtitkár (min. 3 ülés)"
    ),
    name = "Típus"
  ) +
  scale_x_continuous(limits = c(0, max(body_guests_all$meetings_count) + 3.2), breaks = seq(0, 8, 2), expand = c(0, 0)) +
  scale_y_discrete(limits = bg_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Meghívott közjogi méltóságok, biztosok és szakállamtitkárok",
    subtitle = "Államfő (Schmitt Pál), MNB-elnök (Simor), legfőbb ügyész (Polt), főpolgármester (Tarlós) és mások",
    x = "Érintett kormányülések száma (db)",
    y = NULL
  ) +
  base_editorial_theme(9.8) +
  theme(panel.grid.major.y = element_blank(), legend.position = "bottom", legend.justification = c(1, 0.5)) +
  guides(color = guide_legend(nrow = 2, byrow = TRUE))

fig_4b <- (p4b_left | p4b_right) +
  plot_layout(widths = c(1.0, 1.15)) +
  plot_annotation(
    title = "Kik ültek még a kormányülés asztalánál, akik nem voltak kormánytagok? (2010–2012)",
    subtitle = "Az állandó államtitkári mag (Szijjártó, Naszvadi, Varga/Lázár, Gál/Biró, Kovács) mellett államfő, MNB-elnök, főpolgármester és kormánybiztosok is megjelentek",
    caption = "Forrás: Kormányülések összefoglalói (kormany.hu), címlapi jelenléti ívek és a jegyzőkönyvek „Napirendi ponthoz meghívott” bejegyzései.",
    theme = base_editorial_theme(11)
  )

save_both(fig_4b, "fig_4b_nem_kormanytag_jelenlevok", 16.6, 11.0)

# ==============================================================================
# 12. ÁBRA (4C): ADÓFIZETŐI ÓRADÍJ ÉS BÉRKÖLTSÉG
# ==============================================================================
eves_cost <- read.csv(file.path(elemzes_dir, "stat_4c_eves_koltseg.csv"), stringsAsFactors = FALSE)

min_cost_df <- min_att %>%
  mutate(
    emp_m = total_employer_huf / 1e6,
    gov_m = gov_only_gross_huf / 1e6,
    mp_extra_m = (with_mp_gross_huf - gov_only_gross_huf) / 1e6,
    tax_m = (total_employer_huf - with_mp_gross_huf) / 1e6
  ) %>%
  arrange(emp_m)

mc_levels <- min_cost_df$short_label
mc_long <- min_cost_df %>%
  select(short_label, gov_m, mp_extra_m, tax_m) %>%
  pivot_longer(cols = c("gov_m", "mp_extra_m", "tax_m"), names_to = "comp", values_to = "val_m") %>%
  mutate(
    short_label = factor(short_label, levels = mc_levels),
    comp = factor(
      case_when(
        comp == "gov_m" ~ "Kormányzati alapilletmény (Ksztv.)",
        comp == "mp_extra_m" ~ "Képviselői alapdíj (+231 900 Ft/hó)",
        TRUE ~ "Munkáltatói közteher (+27% TB/szocho)"
      ),
      levels = c(
        "Munkáltatói közteher (+27% TB/szocho)",
        "Képviselői alapdíj (+231 900 Ft/hó)",
        "Kormányzati alapilletmény (Ksztv.)"
      )
    )
  )

p4c_left <- ggplot(mc_long, aes(x = val_m, y = short_label, fill = comp)) +
  geom_col(width = 0.72, color = "#FCFCFA", linewidth = 0.2) +
  geom_text(
    data = min_cost_df %>% mutate(short_label = factor(short_label, levels = mc_levels)),
    aes(
      x = emp_m + 0.2,
      y = short_label,
      label = sprintf("%.2f M Ft (%d óra)", emp_m, round(hours_total_est))
    ),
    inherit.aes = FALSE,
    hjust = 0, size = 2.95, fontface = "bold", color = "#0F172A"
  ) +
  scale_fill_manual(
    values = c(
      "Kormányzati alapilletmény (Ksztv.)" = "#21918C",
      "Képviselői alapdíj (+231 900 Ft/hó)" = "#5EC962",
      "Munkáltatói közteher (+27% TB/szocho)" = "#3B528B"
    ),
    breaks = c(
      "Kormányzati alapilletmény (Ksztv.)",
      "Képviselői alapdíj (+231 900 Ft/hó)",
      "Munkáltatói közteher (+27% TB/szocho)"
    ),
    name = "Elem"
  ) +
  scale_x_continuous(limits = c(0, max(min_cost_df$emp_m) + 3.4), expand = c(0, 0)) +
  scale_y_discrete(limits = mc_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Miniszterek ülésezési ideje és bérköltsége (2010–2012)",
    subtitle = "A kormányülésen töltött munkaórákra jutó közpénzköltség (havi 174 órával)",
    x = "Ülésezésre jutó teljes munkáltatói bérköltség (millió Ft)",
    y = NULL
  ) +
  base_editorial_theme(10.2) +
  theme(panel.grid.major.y = element_blank(), legend.position = "bottom") +
  guides(fill = guide_legend(nrow = 2, byrow = TRUE))

ules_cost$year_f <- factor(ules_cost$year, levels = c(2010, 2011, 2012))
ules_cost$cost_k <- ules_cost$all_employer_huf / 1000.0
min_cost_pt <- min(ules_cost$cost_k)

p4c_violin <- ggplot(ules_cost, aes(x = year_f, y = cost_k, fill = year_f)) +
  geom_violin(trim = TRUE, alpha = 0.55, color = "#1E293B", linewidth = 0.45, scale = "width", width = 0.72) +
  geom_boxplot(width = 0.16, outlier.shape = NA, fill = "#FCFCFA", color = "#0F172A", linewidth = 0.5) +
  ggbeeswarm::geom_quasirandom(aes(color = year_f), width = 0.18, size = 1.8, alpha = 0.85, show.legend = FALSE) +
  annotate(
    "text",
    x = 2.18, y = max(ules_cost$cost_k) + 230,
    label = sprintf("Rekord (2012. júl. 4–5., 23,7 óra): %.2f M Ft / ülés", max(ules_cost$all_employer_huf) / 1e6),
    size = 2.95, fontface = "bold", color = "#0F172A", hjust = 0.5
  ) +
  annotate(
    "segment",
    x = 2.52, xend = 2.95, y = 25, yend = min_cost_pt,
    color = "#475569", linewidth = 0.45
  ) +
  annotate(
    "text",
    x = 2.48, y = 25,
    label = sprintf("Min. (2012. okt. 1., 10 perc): %s Ft", format(min(ules_cost$all_employer_huf), big.mark = " ")),
    size = 2.8, fontface = "bold", color = "#334155", hjust = 1
  ) +
  scale_fill_viridis_d(option = "viridis", begin = 0.18, end = 0.85, guide = "none") +
  scale_color_viridis_d(option = "viridis", begin = 0.12, end = 0.78, guide = "none") +
  scale_y_continuous(labels = function(x) paste0(format(x, big.mark = " "), " eFt")) +
  coord_cartesian(ylim = c(-40, max(ules_cost$cost_k) + 390), clip = "off") +
  labs(
    title = "B) Egyetlen kormányülés bérköltsége (violin plot)",
    subtitle = "Teljes ülésterem (miniszterek + államtitkárok + meghívottak)",
    x = "Év",
    y = "Egy ülés személyi bérköltsége (ezer Ft)"
  ) +
  base_editorial_theme(10.2)

yr_long <- eves_cost %>%
  mutate(
    ministers_m = ministers_employer_huf / 1e6,
    others_m = (all_employer_huf - ministers_employer_huf) / 1e6,
    all_m = all_employer_huf / 1e6,
    cf2026_m = counterfactual_2026_employer_huf / 1e6,
    year_lbl = paste0(year, " (", meetings_count, " ülés, ", round(total_hours), " óra)")
  )

yr_levels <- yr_long$year_lbl
yr_bars <- yr_long %>%
  select(year_lbl, ministers_m, others_m) %>%
  pivot_longer(cols = c("ministers_m", "others_m"), names_to = "grp", values_to = "val_m") %>%
  mutate(
    year_lbl = factor(year_lbl, levels = yr_levels),
    grp = factor(
      ifelse(grp == "ministers_m",
             "Kormánytagok (miniszterelnök + miniszterek)",
             "Államtitkárok, szóvivők és meghívottak"),
      levels = c(
        "Államtitkárok, szóvivők és meghívottak",
        "Kormánytagok (miniszterelnök + miniszterek)"
      )
    )
  )

p4c_bottom <- ggplot(yr_bars, aes(x = year_lbl, y = val_m, fill = grp)) +
  geom_col(width = 0.48, color = "#FCFCFA", linewidth = 0.3) +
  geom_point(
    data = yr_long %>% mutate(year_lbl = factor(year_lbl, levels = yr_levels)),
    aes(x = year_lbl, y = cf2026_m, shape = "Ugyanez az ülésezési óraszám 2026-os bérszinten"),
    inherit.aes = FALSE,
    size = 4.0, color = "#440154"
  ) +
  geom_text(
    data = yr_long %>% mutate(year_lbl = factor(year_lbl, levels = yr_levels)),
    aes(
      x = year_lbl,
      y = all_m + 8.0,
      label = sprintf("%.2f M Ft (~%.1f átlagbér-év)", all_m, equiv_avg_worker_years)
    ),
    inherit.aes = FALSE,
    size = 3.1, fontface = "bold", color = "#0F172A"
  ) +
  geom_text(
    data = yr_long %>% mutate(year_lbl = factor(year_lbl, levels = yr_levels)),
    aes(
      x = year_lbl,
      y = cf2026_m + 9.0,
      label = sprintf("2026-os bérekkel: %.1f M Ft", cf2026_m)
    ),
    inherit.aes = FALSE,
    size = 3.0, fontface = "bold", color = "#440154"
  ) +
  scale_fill_manual(
    values = c(
      "Kormánytagok (miniszterelnök + miniszterek)" = "#21918C",
      "Államtitkárok, szóvivők és meghívottak" = "#FDE725"
    ),
    breaks = c(
      "Kormánytagok (miniszterelnök + miniszterek)",
      "Államtitkárok, szóvivők és meghívottak"
    ),
    name = "2010–2012 bérköltség"
  ) +
  scale_shape_manual(
    values = c("Ugyanez az ülésezési óraszám 2026-os bérszinten" = 18),
    name = "Összevetés"
  ) +
  scale_y_continuous(limits = c(0, max(yr_long$cf2026_m) + 26), labels = function(x) paste0(x, " M Ft")) +
  labs(
    title = "C) Éves összesített bérköltség: 102,04 millió Ft (2026-os bérszinten: 360,2 millió Ft)",
    x = NULL,
    y = "Munkáltatói bérköltség (M Ft)"
  ) +
  base_editorial_theme(10.2) +
  theme(legend.position = "bottom") +
  guides(fill = guide_legend(nrow = 2, byrow = TRUE), shape = guide_legend(nrow = 1))

fig_4c <- ((p4c_left | p4c_violin) + plot_layout(widths = c(1.22, 0.92))) / p4c_bottom +
  plot_layout(heights = c(1.85, 1.05)) +
  plot_annotation(
    title = "Mennyibe került az adófizetőknek a 126 kormányülés személyi bérköltsége? (2010–2012)",
    subtitle = "A Ksztv. 38 650 Ft-os illetményalap-szorzói, az országgyűlési képviselői alapdíj-halmozás (+231 900 Ft/hó) és a +27% TB/szocho teher alapján",
    caption = "Forrás: 2010. évi XLIII. tv. (Ksztv.), 1990. évi LV. tv., KSH bruttó átlagkeresetek és a kormányülések jegyzőkönyvi jelenléti/időtartam-adatai (780,5 ülésezési óra).",
    theme = base_editorial_theme(11)
  )

save_both(fig_4c, "fig_4c_adofizetoi_koltseg", 16.2, 11.6)

# ==============================================================================
# 13. ÁBRA (4D): LEGTÖBBSZÖR VISSZATÉRŐ ÜGYEK, TÁRCA-VISSZADOBÁSI ARÁNY ÉS HÉTNAPOK
# ==============================================================================
rec_df <- read.csv(file.path(elemzes_dir, "stat_4d_visszatero_ugyek.csv"), stringsAsFactors = FALSE)
eff_df <- read.csv(file.path(elemzes_dir, "stat_4d_tarca_eredmenyesseg.csv"), stringsAsFactors = FALSE)
dow_df <- read.csv(file.path(elemzes_dir, "stat_4d_het_napjai.csv"), stringsAsFactors = FALSE)

rec_ord <- rec_df %>% arrange(agenda_items)
rec_levels <- rec_ord$issue
rec_ord$issue <- factor(rec_ord$issue, levels = rec_levels)

p4d_left <- ggplot(rec_ord, aes(x = agenda_items, y = issue, fill = meetings_count)) +
  geom_col(width = 0.72) +
  geom_text(
    aes(label = paste0(agenda_items, " pont (", meetings_count, " ülésen)")),
    hjust = -0.06, size = 2.95, fontface = "bold", color = "#0F172A"
  ) +
  scale_fill_viridis_c(
    option = "viridis",
    direction = -1,
    end = 0.92,
    name = "Érintett ülések (db)",
    guide = guide_colorbar(direction = "horizontal", barwidth = unit(3.4, "cm"), barheight = unit(0.35, "cm"), title.position = "top")
  ) +
  scale_x_continuous(limits = c(0, max(rec_ord$agenda_items) + 88), expand = c(0, 0)) +
  scale_y_discrete(limits = rec_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "A) Mely témák jöttek elő legtöbbször?",
    subtitle = "Napirendi pontok száma és hány különböző ülésen tértek vissza",
    x = "Napirendi pontok száma (db)",
    y = NULL
  ) +
  base_editorial_theme(10.2) +
  theme(panel.grid.major.y = element_blank(), legend.position = "bottom")

eff_ord <- eff_df %>% arrange(dropped_pct)
eff_levels <- eff_ord$ministry
eff_long <- eff_ord %>%
  mutate(
    acc_share = accepted_count / total_items,
    disc_share = discussed_count / total_items,
    drop_share = dropped_count / total_items
  ) %>%
  select(ministry, acc_share, disc_share, drop_share) %>%
  pivot_longer(cols = c("acc_share", "disc_share", "drop_share"), names_to = "outcome", values_to = "share") %>%
  mutate(
    ministry = factor(ministry, levels = eff_levels),
    outcome = factor(
      case_when(
        outcome == "acc_share" ~ "Elfogadva (azonnal / feltétellel / két ülés közt)",
        outcome == "disc_share" ~ "Megvitatva / tudomásul véve",
        TRUE ~ "Levéve / elnapolva / elutasítva"
      ),
      levels = c(
        "Levéve / elnapolva / elutasítva",
        "Megvitatva / tudomásul véve",
        "Elfogadva (azonnal / feltétellel / két ülés közt)"
      )
    )
  )

p4d_top_right <- ggplot(eff_long, aes(x = share, y = ministry, fill = outcome)) +
  geom_col(width = 0.68, position = "stack", color = "#FCFCFA", linewidth = 0.25) +
  geom_text(
    data = eff_ord %>% mutate(ministry = factor(ministry, levels = eff_levels)),
    aes(x = 1.02, y = ministry, label = sprintf("Levéve: %.1f%%", dropped_pct)),
    inherit.aes = FALSE,
    hjust = 0, size = 2.95, fontface = "bold", color = "#440154"
  ) +
  scale_fill_manual(
    values = c(
      "Elfogadva (azonnal / feltétellel / két ülés közt)" = "#21918C",
      "Megvitatva / tudomásul véve" = "#5EC962",
      "Levéve / elnapolva / elutasítva" = "#440154"
    ),
    breaks = c(
      "Elfogadva (azonnal / feltétellel / két ülés közt)",
      "Megvitatva / tudomásul véve",
      "Levéve / elnapolva / elutasítva"
    ),
    name = "Döntési kimenet"
  ) +
  scale_x_continuous(limits = c(0, 1.30), breaks = c(0, 0.25, 0.5, 0.75, 1.0), labels = percent_format(), expand = c(0, 0)) +
  scale_y_discrete(limits = eff_levels, drop = FALSE) +
  coord_cartesian(clip = "off") +
  labs(
    title = "B) Melyik tárca anyagait vették le legtöbbször?",
    subtitle = "Pintér (BM: 6,1%) és Martonyi (KÜM: 7,1%) javaslatai mentek át legsimábban",
    x = "Előterjesztések aránya",
    y = NULL
  ) +
  base_editorial_theme(10.0) +
  theme(panel.grid.major.y = element_blank(), legend.position = "bottom") +
  guides(fill = guide_legend(nrow = 3, byrow = TRUE))

dow_df <- dow_df %>%
  arrange(day_order) %>%
  mutate(
    day_name = factor(day_name, levels = day_name),
    day_type = ifelse(is_weekend == "True", "Hétvégi rendkívüli ülés (7 db)", "Hétköznapi ülés (119 db)")
  )

p4d_bot_right <- ggplot(dow_df, aes(x = day_name, y = meetings_count, fill = day_type)) +
  geom_col(width = 0.62) +
  geom_text(
    aes(label = paste0(meetings_count, " db")),
    vjust = -0.35, size = 3.05, fontface = "bold", color = "#0F172A"
  ) +
  scale_fill_manual(
    values = c(
      "Hétköznapi ülés (119 db)" = "#21918C",
      "Hétvégi rendkívüli ülés (7 db)" = "#FDE725"
    ),
    name = NULL
  ) +
  scale_y_continuous(limits = c(0, 98), expand = c(0, 0)) +
  labs(
    title = "C) Ülésnapok: szerdai főszabály + 7 hétvégi ülés",
    subtitle = "4 vasárnapi és 3 szombati ülés (pl. 2010. okt. 10. vörösiszap-katasztrófa)",
    x = NULL,
    y = "Ülések száma (db)"
  ) +
  base_editorial_theme(10.0) +
  theme(panel.grid.major.x = element_blank(), legend.position = "bottom")

fig_4d <- (p4d_left | (p4d_top_right / p4d_bot_right + plot_layout(heights = c(1.28, 0.95)))) +
  plot_layout(widths = c(1.12, 1.0)) +
  plot_annotation(
    title = "Visszatérő kulcstémák, tárcánkénti elfogadási fegyelem és rendkívüli hétvégi ülések (2010–2012)",
    subtitle = "Az igazságügyi kódexek (229 pont, 97 ülésen), az adóügyek (153 pont) és a kormányhivatalok/járások (150 pont) vezetik a toplistát",
    caption = paste0("Forrás: Kormányülések összefoglalói (kormany.hu), strukturált napirendi blokkok szöveges elemzése (", ifelse(grepl("v2", elemzes_dir), "v2 AI-lektorált OCR", "v1 eredeti OCR"), ")."),
    theme = base_editorial_theme(11)
  )

save_both(fig_4d, "fig_4d_extremitasok_es_visszatero_ugyek", 16.4, 11.2)
