#!/usr/bin/env Rscript
# Hat részes R (ggplot2 + viridis + geom_violin + patchwork) elemzési csomag
# a 2010–2012. évi kormányülések jegyzőkönyveihez / összefoglalóihoz.

suppressPackageStartupMessages({
  library(ggplot2)
  library(dplyr)
  library(tidyr)
  library(readr)
  library(viridis)
  library(patchwork)
  library(ggbeeswarm)
  library(ggrepel)
  library(scales)
  library(ragg)
  library(svglite)
})

args <- commandArgs(trailingOnly = TRUE)
out_dir <- if (length(args) >= 1) args[1] else "elemzes"
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
is_v2 <- grepl("v2", out_dir)
ed_tag <- if (is_v2) "v2 nagy felbontású + AI-lektorált OCR" else "v1 eredeti (98 DPI) OCR"

save_both <- function(plot_obj, stem, w, h) {
  png_p <- file.path(out_dir, paste0(stem, ".png"))
  svg_p <- file.path(out_dir, paste0(stem, ".svg"))
  agg_png(png_p, width = w, height = h, units = "in", res = 220)
  print(plot_obj)
  invisible(dev.off())
  svglite(svg_p, width = w, height = h)
  print(plot_obj)
  invisible(dev.off())
  cat(sprintf("[✓] Mentve: %s (%.1f x %.1f in)\n", png_p, w, h))
}

base_caption <- paste0("Forrás: kormany.hu – Kormányülések összefoglalói (2010–2012, 126 ülés)  |  Adatforrás: ", ed_tag)

# ==============================================================================
# 1A. TÉMÁK MEGOSZLÁSA SZAKTERÜLETENKÉNT ÉS IDŐBELI DINAMIKÁJA
# ==============================================================================
df_1a <- read_csv(file.path(out_dir, "stat_1a_temakorok.csv"), show_col_types = FALSE)

dom_order <- df_1a %>%
  group_by(domain) %>%
  summarise(tot = sum(count), .groups = "drop") %>%
  arrange(desc(tot)) %>%
  pull(domain)

q_levels <- sort(unique(df_1a$quarter))

df_1a_q <- df_1a %>%
  group_by(quarter, domain) %>%
  summarise(count = sum(count), .groups = "drop") %>%
  complete(quarter = q_levels, domain = dom_order, fill = list(count = 0)) %>%
  mutate(
    domain = factor(domain, levels = dom_order),
    quarter = factor(quarter, levels = q_levels)
  )

p_1a_left <- ggplot(df_1a_q, aes(x = quarter, y = count, fill = domain)) +
  geom_col(position = "fill", width = 0.78, color = "#0f172a", linewidth = 0.22) +
  scale_y_continuous(labels = percent_format(accuracy = 1), expand = expansion(mult = c(0, 0.02))) +
  scale_fill_viridis_d(name = "Szakterület / kulcstéma:", option = "viridis", direction = -1) +
  labs(
    title = "Negyedéves aránymegoszlás (2010 Q2 – 2012 Q4)",
    x = "Negyedév",
    y = "Napirendi pontok aránya (%)"
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid.major.x = element_blank(),
    axis.text.x = element_text(angle = 35, hjust = 1, face = "bold", color = "#334155"),
    axis.title = element_text(face = "bold", color = "#334155")
  )

df_1a_yr <- df_1a %>%
  group_by(year, domain) %>%
  summarise(count = sum(count), .groups = "drop") %>%
  group_by(year) %>%
  mutate(pct = count / sum(count) * 100) %>%
  ungroup() %>%
  mutate(domain_rev = factor(domain, levels = rev(dom_order)))

p_1a_right <- ggplot(df_1a_yr, aes(x = count, y = domain_rev, fill = factor(year))) +
  geom_col(position = position_dodge(width = 0.78), width = 0.7, color = "#0f172a", linewidth = 0.22) +
  geom_text(
    aes(label = sprintf("%d (%.0f%%)", count, pct)),
    position = position_dodge(width = 0.78),
    hjust = -0.08, size = 2.65, fontface = "bold", color = "#1e293b"
  ) +
  scale_fill_viridis_d(name = "Év:", option = "viridis", begin = 0.2, end = 0.85) +
  scale_x_continuous(
    limits = c(0, max(df_1a_yr$count) * 1.32),
    expand = expansion(mult = c(0, 0.02))
  ) +
  labs(
    title = "Évenkénti darabszám és részarány",
    x = "Napirendi pontok száma (db)",
    y = NULL
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0f172a", size = 9.6),
    axis.title.x = element_text(face = "bold", color = "#334155")
  )

fig_1a <- (p_1a_left + p_1a_right + plot_layout(widths = c(1.35, 1.25))) +
  plot_annotation(
    title = "1A. Témák megoszlása szakterületenként és időbeli dinamikája (2010–2012)",
    subtitle = sprintf("Az államigazgatási/alkotmányozási és a gazdasági/költségvetési témák adják a napirend gerincét (n = %s napirendi blokk)", format(sum(df_1a$count), big.mark = " ")),
    caption = base_caption,
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.5, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0),
      legend.position = "bottom",
      legend.box = "vertical",
      plot.margin = margin(12, 14, 10, 12)
    )
  )
save_both(fig_1a, "fig_1a_temakorok_dinamika", 16.5, 8.6)


# ==============================================================================
# 1B. DÖNTÉSTÍPUSOK ALAKULÁSA (2010–2012)
# ==============================================================================
df_1b <- read_csv(file.path(out_dir, "stat_1b_dontestipusok.csv"), show_col_types = FALSE)

dec_levels <- c(
  "Módosítás nélkül elfogadta",
  "Módosítással / feltétellel fogadta el",
  "Két ülés között kiadható (utóegyeztetéssel)",
  "Megvitatta / tudomásul vette",
  "Levette / elnapolta / nem fogadta el"
)

df_1b_q <- df_1b %>%
  group_by(quarter, decision_type) %>%
  summarise(count = sum(count), .groups = "drop") %>%
  complete(quarter = q_levels, decision_type = dec_levels, fill = list(count = 0)) %>%
  mutate(
    decision_type = factor(decision_type, levels = dec_levels),
    quarter = factor(quarter, levels = q_levels)
  )

p_1b_left <- ggplot(df_1b_q, aes(x = quarter, y = count, fill = decision_type)) +
  geom_col(position = "fill", width = 0.78, color = "#0f172a", linewidth = 0.25) +
  scale_y_continuous(labels = percent_format(accuracy = 1), expand = expansion(mult = c(0, 0.02))) +
  scale_fill_viridis_d(name = "Döntés típusa:", option = "viridis", direction = -1, end = 0.94) +
  labs(
    title = "Döntéstípusok aránya negyedévenként",
    x = "Negyedév",
    y = "Arány (%)"
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid.major.x = element_blank(),
    axis.text.x = element_text(angle = 35, hjust = 1, face = "bold", color = "#334155"),
    axis.title = element_text(face = "bold", color = "#334155")
  )

df_1b_yr <- df_1b %>%
  group_by(year, decision_type) %>%
  summarise(count = sum(count), .groups = "drop") %>%
  group_by(year) %>%
  mutate(pct = count / sum(count) * 100) %>%
  ungroup() %>%
  mutate(dec_rev = factor(decision_type, levels = rev(dec_levels)))

p_1b_right <- ggplot(df_1b_yr, aes(x = count, y = dec_rev, fill = factor(year))) +
  geom_col(position = position_dodge(width = 0.78), width = 0.7, color = "#0f172a", linewidth = 0.25) +
  geom_text(
    aes(label = sprintf("%d (%.1f%%)", count, pct)),
    position = position_dodge(width = 0.78),
    hjust = -0.08, size = 2.8, fontface = "bold", color = "#1e293b"
  ) +
  scale_fill_viridis_d(name = "Év:", option = "viridis", begin = 0.2, end = 0.85) +
  scale_x_continuous(
    limits = c(0, max(df_1b_yr$count) * 1.34),
    expand = expansion(mult = c(0, 0.02))
  ) +
  labs(
    title = "Döntéstípusok évenkénti bontásban",
    x = "Napirendi pontok száma (db)",
    y = NULL
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", color = "#0f172a", size = 9.8),
    axis.title.x = element_text(face = "bold", color = "#334155")
  )

fig_1b <- (p_1b_left + p_1b_right + plot_layout(widths = c(1.3, 1.25))) +
  plot_annotation(
    title = "1B. Kormányülési döntéstípusok megoszlása és időbeli alakulása (2010–2012)",
    subtitle = "Elfogadás (sima vagy módosítással), megvitatás / tudomásul vétel, két ülés közötti kiadás és napirendről levétel / elnapolás",
    caption = base_caption,
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.5, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0),
      legend.position = "bottom",
      legend.box = "vertical",
      plot.margin = margin(12, 14, 10, 12)
    )
  )
save_both(fig_1b, "fig_1b_dontestipusok", 16.0, 8.0)


# ==============================================================================
# 2A. TÁRCÁK AKTIVITÁSA ÉS TÁRCAKÖZI EGYÜTTMŰKÖDÉSI / EGYEZTETÉSI MÁTRIX
# ==============================================================================
df_2a <- read_csv(file.path(out_dir, "stat_2a_tarcak_aktivitas.csv"), show_col_types = FALSE) %>%
  filter(ministry != "Kormánybiztosok / egyéb")

m_order <- df_2a %>% arrange(desc(total_count)) %>% pull(ministry)
df_2a <- df_2a %>% mutate(ministry_rev = factor(ministry, levels = rev(m_order)))

df_2a_long <- df_2a %>%
  select(ministry_rev, solo_count, joint_count) %>%
  pivot_longer(cols = c(solo_count, joint_count), names_to = "type", values_to = "cnt") %>%
  mutate(type = factor(type, levels = c("joint_count", "solo_count")))

p_2a_left <- ggplot(df_2a_long, aes(x = cnt, y = ministry_rev, fill = type)) +
  geom_col(width = 0.68, color = "#0f172a", linewidth = 0.28) +
  geom_point(
    data = df_2a,
    aes(x = debate_followup_count, y = ministry_rev, shape = "Vita / feladat / utóegyeztetés"),
    inherit.aes = FALSE,
    size = 3.6, fill = "#ef4444", color = "#0f172a", stroke = 0.6
  ) +
  geom_text(
    data = df_2a,
    aes(
      x = total_count, y = ministry_rev,
      label = sprintf("%d db (utóegyezt./vita: %d)", total_count, debate_followup_count)
    ),
    inherit.aes = FALSE,
    hjust = -0.06, size = 3.0, fontface = "bold", color = "#0f172a"
  ) +
  scale_fill_manual(
    name = "Előterjesztés:",
    breaks = c("solo_count", "joint_count"),
    values = c("solo_count" = "#21918c", "joint_count" = "#fde725"),
    labels = c("solo_count" = "Egyéni", "joint_count" = "Társ-előterjesztett")
  ) +
  scale_shape_manual(name = NULL, values = c("Vita / feladat / utóegyeztetés" = 23)) +
  scale_x_continuous(
    limits = c(0, max(df_2a$total_count) * 1.44),
    expand = expansion(mult = c(0, 0.02))
  ) +
  labs(
    title = "Minisztériumok előterjesztési és egyeztetési volumene",
    x = "Napirendi pontok száma (db)",
    y = NULL
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid.major.y = element_blank(),
    axis.text.y = element_text(face = "bold", size = 10.5, color = "#0f172a"),
    axis.title.x = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

df_2a_mat <- read_csv(file.path(out_dir, "stat_2a_tarcakozi_matrix.csv"), show_col_types = FALSE) %>%
  filter(ministry_a %in% m_order & ministry_b %in% m_order) %>%
  mutate(
    ministry_a = factor(ministry_a, levels = m_order),
    ministry_b = factor(ministry_b, levels = rev(m_order))
  )

mat_max <- max(df_2a_mat$cooperations, na.rm = TRUE)

p_2a_right <- ggplot(df_2a_mat, aes(x = ministry_a, y = ministry_b)) +
  geom_tile(
    data = df_2a_mat %>% filter(cooperations == 0),
    fill = "#f1f5f9", color = "#cbd5e1", linewidth = 0.3
  ) +
  geom_tile(
    data = df_2a_mat %>% filter(cooperations > 0),
    aes(fill = cooperations),
    color = "#ffffff", linewidth = 0.4
  ) +
  geom_text(
    data = df_2a_mat %>% filter(cooperations > 0),
    aes(
      label = cooperations,
      color = I(ifelse(sqrt(cooperations) / sqrt(mat_max) > 0.60, "#0f172a", "#ffffff"))
    ),
    fontface = "bold", size = 3.15
  ) +
  scale_fill_viridis_c(
    name = "Közös előterjesztés / egyeztetés (db):",
    option = "viridis", trans = "sqrt"
  ) +
  guides(
    fill = guide_colorbar(
      direction = "horizontal",
      barwidth = unit(6.5, "cm"), barheight = unit(0.4, "cm"),
      title.position = "left", title.vjust = 0.85
    )
  ) +
  labs(
    title = "Tárcaközi közös előterjesztések és egyeztetések mátrixa",
    x = NULL, y = NULL
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.grid = element_blank(),
    axis.text.x = element_text(angle = 35, hjust = 1, face = "bold", color = "#0f172a", size = 9.8),
    axis.text.y = element_text(face = "bold", color = "#0f172a", size = 9.8),
    legend.position = "bottom"
  )

fig_2a <- (p_2a_left + p_2a_right + plot_layout(widths = c(1.28, 1.12))) +
  plot_annotation(
    title = "2A. Tárcák előterjesztői aktivitása és tárcaközi egyeztetési kapcsolatok (2010–2012)",
    subtitle = "A KIM–NGM–NFM–NEFMI/EMMI négyszög adja a kormányzati koordináció és az ülés utáni egyeztetési feladatok gerincét",
    caption = base_caption,
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.5, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0),
      plot.margin = margin(12, 14, 10, 12)
    )
  )
save_both(fig_2a, "fig_2a_tarcak_aktivitas_es_egyeztetes", 16.5, 8.2)


# ==============================================================================
# 2B. JELENLÉTI ÉS IDŐTARTAM-MINTÁZATOK (VIOLIN PLOT + NAPSZAKI SÁVOK)
# ==============================================================================
df_2b <- read_csv(file.path(out_dir, "stat_2b_jelenlet_idotartam.csv"), show_col_types = FALSE) %>%
  mutate(
    start_date = as.Date(start_date),
    has_duration = as.logical(has_duration),
    is_multi_day = as.logical(is_multi_day),
    duration_hours = as.numeric(duration_hours),
    start_hour = as.numeric(start_hour),
    end_hour = as.numeric(end_hour)
  )

df_dur <- df_2b %>% filter(has_duration & !is.na(duration_hours))

p_2b_span <- ggplot(df_dur, aes(x = start_date)) +
  geom_hline(yintercept = 18, linetype = "dashed", color = "#dc2626", linewidth = 0.45, alpha = 0.8) +
  annotate(
    "text", x = as.Date("2010-11-15"), y = 18.6, hjust = 0,
    label = "18:00 (estig nyúló ülések határa)", color = "#dc2626", size = 2.9, fontface = "italic"
  ) +
  geom_linerange(
    aes(ymin = start_hour, ymax = end_hour, color = duration_hours),
    linewidth = 1.35, alpha = 0.9
  ) +
  geom_point(aes(y = start_hour), size = 1.3, color = "#0f172a") +
  geom_point(aes(y = end_hour, shape = is_multi_day), size = 1.9, fill = "#fde725", color = "#0f172a", stroke = 0.35) +
  scale_y_continuous(
    breaks = seq(6, 26, by = 3),
    labels = function(h) sprintf("%02d:00%s", h %% 24, ifelse(h >= 24, " (+1 nap)", "")),
    expand = expansion(mult = c(0.03, 0.05))
  ) +
  scale_x_date(date_breaks = "3 months", date_labels = "%Y.%m.") +
  scale_color_viridis_c(name = "Ülés hossza (óra):", option = "viridis") +
  scale_shape_manual(
    name = "Típus:",
    values = c(`FALSE` = 21, `TRUE` = 23),
    labels = c(`FALSE` = "Egynapos", `TRUE` = "Kétnapos ülés")
  ) +
  guides(
    color = guide_colorbar(direction = "horizontal", barwidth = unit(5.5, "cm"), barheight = unit(0.38, "cm"), title.position = "left")
  ) +
  labs(
    title = "Ülések napszaki sávja (kezdéstől befejezésig, 2010. nov. – 2012. dec.)",
    x = NULL, y = "Napszak (óra)"
  ) +
  theme_minimal(base_size = 10.8) +
  theme(
    plot.title = element_text(face = "bold", size = 11.8, color = "#0f172a"),
    panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.4),
    axis.text.x = element_text(face = "bold", color = "#334155"),
    axis.title.y = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

yr_dur_cols <- viridis(3, begin = 0.22, end = 0.82)
p_2b_vio <- ggplot(df_dur, aes(x = factor(year), y = duration_hours)) +
  geom_violin(aes(fill = factor(year)), alpha = 0.38, trim = TRUE, color = "#1e293b", show.legend = FALSE) +
  geom_boxplot(width = 0.14, fill = "white", color = "#0f172a", outlier.shape = NA, linewidth = 0.45) +
  geom_quasirandom(
    aes(fill = factor(year)),
    shape = 21, color = "#0f172a", stroke = 0.35, size = 2.2, width = 0.22, alpha = 0.9, show.legend = FALSE
  ) +
  scale_fill_viridis_d(option = "viridis", begin = 0.22, end = 0.82) +
  labs(
    title = "Üléshossz eloszlása (Violin plot)",
    x = "Év (2010: nov–dec.)", y = "Időtartam (óra)"
  ) +
  theme_minimal(base_size = 10.8) +
  theme(
    plot.title = element_text(face = "bold", size = 11.8, color = "#0f172a"),
    panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.4),
    axis.text.x = element_text(face = "bold", size = 10, color = "#0f172a"),
    axis.title = element_text(face = "bold", color = "#334155")
  )

# Jelenléti idősor (jelenlévők, résidős jelenlévők, napirendi meghívottak)
df_att_long <- df_2b %>%
  select(start_date, year, attendees_count, partial_attendees, invited_mentions) %>%
  pivot_longer(
    cols = c(attendees_count, invited_mentions, partial_attendees),
    names_to = "metric", values_to = "val"
  ) %>%
  mutate(
    metric_lbl = factor(
      metric,
      levels = c("attendees_count", "invited_mentions", "partial_attendees"),
      labels = c(
        "Jelenlévők száma a címlapon (fő)",
        "Napirendi ponthoz meghívott említések (db)",
        "Résidő-megkötéssel jelen lévők (fő)"
      )
    )
  )

p_2b_att <- ggplot(df_att_long, aes(x = start_date, y = val, color = metric_lbl)) +
  geom_line(linewidth = 0.65, alpha = 0.88) +
  geom_point(size = 1.5, alpha = 0.9) +
  scale_color_viridis_d(name = "Jelenléti mutató:", option = "viridis", begin = 0.12, end = 0.86) +
  scale_x_date(date_breaks = "3 months", date_labels = "%Y.%m.") +
  labs(
    title = "Jelenlévők, napirendi meghívottak és résidős jelenlét alakulása (2010–2012)",
    x = "Ülés dátuma", y = "Fő / említés (db)"
  ) +
  theme_minimal(base_size = 10.8) +
  theme(
    plot.title = element_text(face = "bold", size = 11.8, color = "#0f172a"),
    panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.4),
    axis.text.x = element_text(face = "bold", color = "#334155"),
    axis.title = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

fig_2b <- ((p_2b_span + p_2b_vio + plot_layout(widths = c(2.4, 1.0))) / p_2b_att) +
  plot_layout(heights = c(1.25, 1.0)) +
  plot_annotation(
    title = "2B. Kormányülések időtartama, napszaki elhelyezkedése és jelenléti mintázatai (2010–2012)",
    subtitle = "99 ülés pontos óra-perces lábjegyzettel (átlag: 6,8 óra/ülés; a kétnapos ülések elérik a 15–22 órát) + meghívottak bevonása 2012-ben megugrik",
    caption = base_caption,
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.3, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0),
      plot.margin = margin(12, 14, 10, 12)
    )
  )
save_both(fig_2b, "fig_2b_jelenlet_es_idotartam", 16.0, 9.6)


# ==============================================================================
# 3A. KIEMELT PÉNZÜGYI ÉS INTÉZMÉNYI REFORMÜGYEK IDŐVONALA (2010–2012)
# ==============================================================================
df_3a <- read_csv(file.path(out_dir, "stat_3a_kiemelt_ugyek.csv"), show_col_types = FALSE) %>%
  mutate(start_date = as.Date(start_date))

ft_totals <- df_3a %>%
  group_by(topic) %>%
  summarise(
    total_items = sum(agenda_items_hitting),
    total_mentions = sum(mentions),
    .groups = "drop"
  ) %>%
  arrange(desc(total_mentions), desc(total_items))

ft_levels <- rev(ft_totals$topic)
df_3a_plot <- df_3a %>%
  filter(mentions > 0) %>%
  mutate(
    weight = pmax(1, agenda_items_hitting),
    topic_f = factor(topic, levels = ft_levels)
  )
ft_totals <- ft_totals %>% mutate(topic_f = factor(topic, levels = ft_levels))

p_3a_time <- ggplot(df_3a_plot, aes(x = start_date, y = topic_f)) +
  geom_vline(
    xintercept = as.Date(c("2011-01-01", "2012-01-01")),
    linetype = "dashed", color = "#94a3b8", linewidth = 0.45
  ) +
  geom_point(
    aes(size = mentions, fill = mentions),
    shape = 21, color = "#0f172a", stroke = 0.38, alpha = 0.88
  ) +
  scale_x_date(
    limits = c(as.Date("2010-05-15"), as.Date("2012-12-31")),
    date_breaks = "2 months", date_labels = "%Y.%m."
  ) +
  scale_y_discrete(limits = ft_levels, drop = FALSE) +
  scale_fill_viridis_c(
    name = "Szöveges említések száma az adott ülésen (db):",
    option = "viridis", trans = "sqrt", breaks = c(1, 2, 5, 10, 20)
  ) +
  scale_size_continuous(range = c(2.0, 7.5), guide = "none") +
  guides(
    fill = guide_colorbar(
      direction = "horizontal", barwidth = unit(7.5, "cm"), barheight = unit(0.4, "cm"),
      title.position = "left", title.vjust = 0.85
    )
  ) +
  labs(
    title = "Mikor kerültek a Kormány elé a 2010–2012-es korszak kulcstémái?",
    x = "Kormányülés dátuma", y = NULL
  ) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 12, color = "#0f172a"),
    panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.45),
    panel.grid.major.y = element_line(color = "#e2e8f0", linewidth = 0.5),
    axis.text.y = element_text(face = "bold", size = 9.6, color = "#0f172a"),
    axis.text.x = element_text(angle = 35, hjust = 1, face = "bold", color = "#334155"),
    axis.title.x = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

p_3a_bar <- ggplot(ft_totals, aes(x = total_mentions, y = topic_f)) +
  geom_col(aes(fill = total_mentions), width = 0.65, color = "#0f172a", linewidth = 0.26, show.legend = FALSE) +
  geom_text(
    aes(label = sprintf("%d említés (%d pont)", total_mentions, total_items)),
    hjust = -0.06, size = 2.75, fontface = "bold", color = "#0f172a"
  ) +
  scale_fill_viridis_c(option = "viridis", trans = "sqrt", begin = 0.18, end = 0.92) +
  scale_x_continuous(
    limits = c(0, max(ft_totals$total_mentions) * 1.74),
    expand = expansion(mult = c(0, 0.02))
  ) +
  scale_y_discrete(limits = ft_levels, drop = FALSE) +
  labs(title = "Összes említés (napirendi pont)", x = "Említések száma (db)", y = NULL) +
  theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(face = "bold", size = 11.5, color = "#0f172a", hjust = 0.5),
    panel.grid.major.y = element_blank(),
    axis.text.y = element_blank(),
    axis.title.x = element_text(face = "bold", color = "#334155")
  )

fig_3a <- (p_3a_time + p_3a_bar + plot_layout(widths = c(3.05, 1.25))) +
  plot_annotation(
    title = "3A. A 2010–2012-es korszak kiemelt politikai, pénzügyi és intézményi ügyeinek idővonala",
    subtitle = "15 kulcstéma megjelenése a 126 kormányülésen (beleértve a 'Napirend előtt' elhangzott IMF-, honosítási és EU-tájékoztatókat is)",
    caption = paste0(
      base_caption,
      "\nMegjegyzés: az államfőváltás (0 említés), a Békemenet/Milla (0) és a NER meghirdetése (1) parlamenti/utcai színtéren zajlott, kormányülési napirenden nem szerepelt."
    ),
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.3, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.6, color = "#64748b", hjust = 0, lineheight = 1.2),
      plot.margin = margin(12, 16, 10, 12)
    )
  )
save_both(fig_3a, "fig_3a_kiemelt_ugyek_idovonala", 17.0, 10.4)


# ==============================================================================
# 3B. INTENZITÁSI HŐTÉRKÉP (HÓNAP × ÉV, 2010–2012)
# ==============================================================================
df_3b <- read_csv(file.path(out_dir, "stat_3b_honap_ev_hoterkep.csv"), show_col_types = FALSE)

hu_m_names <- c(
  "Jan.", "Febr.", "Márc.", "Ápr.", "Máj.", "Jún.",
  "Júl.", "Aug.", "Szept.", "Okt.", "Nov.", "Dec."
)

df_3b <- df_3b %>%
  mutate(
    month_f = factor(month, levels = 1:12, labels = hu_m_names),
    year_f  = factor(year, levels = c(2012, 2011, 2010)),
    is_pre  = (year == 2010 & month <= 4)
  )

max_m_topics <- max(df_3b$topics, na.rm = TRUE)

p_3b_total <- ggplot(df_3b, aes(x = month_f, y = year_f)) +
  geom_tile(
    data = df_3b %>% filter(is_pre),
    fill = "#e2e8f0", color = "#ffffff", linewidth = 0.8
  ) +
  geom_text(
    data = df_3b %>% filter(is_pre),
    label = "–", color = "#64748b", fontface = "bold", size = 4
  ) +
  geom_tile(
    data = df_3b %>% filter(!is_pre),
    aes(fill = topics), color = "#ffffff", linewidth = 0.8
  ) +
  geom_text(
    data = df_3b %>% filter(!is_pre),
    aes(
      label = sprintf("%d téma\n(%d ülés)", topics, meetings),
      color = I(ifelse(topics / max_m_topics > 0.56, "#0f172a", "#ffffff"))
    ),
    fontface = "bold", size = 3.2, lineheight = 1.05
  ) +
  scale_y_discrete(limits = c("2012", "2011", "2010"), drop = FALSE) +
  scale_fill_viridis_c(
    name = "Havi összes tárgyalt téma (db):",
    option = "viridis"
  ) +
  guides(
    fill = guide_colorbar(
      direction = "horizontal", barwidth = unit(7.5, "cm"), barheight = unit(0.42, "cm"),
      title.position = "left", title.vjust = 0.85
    )
  ) +
  labs(
    title = "A) Havi összes tárgyalt témaszám és ülésszám (Hónap × Év)",
    x = NULL, y = "Év"
  ) +
  theme_minimal(base_size = 11.5) +
  theme(
    plot.title = element_text(face = "bold", size = 12.2, color = "#0f172a"),
    panel.grid = element_blank(),
    axis.text.x = element_text(face = "bold", size = 10.5, color = "#0f172a"),
    axis.text.y = element_text(face = "bold", size = 11.5, color = "#0f172a"),
    axis.title.y = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

max_m_avg <- max(df_3b$avg_topics, na.rm = TRUE)

p_3b_avg <- ggplot(df_3b, aes(x = month_f, y = year_f)) +
  geom_tile(
    data = df_3b %>% filter(is_pre),
    fill = "#e2e8f0", color = "#ffffff", linewidth = 0.8
  ) +
  geom_text(
    data = df_3b %>% filter(is_pre),
    label = "–", color = "#64748b", fontface = "bold", size = 4
  ) +
  geom_tile(
    data = df_3b %>% filter(!is_pre),
    aes(fill = avg_topics), color = "#ffffff", linewidth = 0.8
  ) +
  geom_text(
    data = df_3b %>% filter(!is_pre),
    aes(
      label = sprintf("%.1f\ntéma/ülés\n(%d old.)", avg_topics, pages),
      color = I(ifelse(avg_topics / max_m_avg > 0.56, "#0f172a", "#ffffff"))
    ),
    fontface = "bold", size = 2.95, lineheight = 1.0
  ) +
  scale_y_discrete(limits = c("2012", "2011", "2010"), drop = FALSE) +
  scale_fill_viridis_c(
    name = "Átlagos témaszám ülésenként (db/ülés):",
    option = "viridis"
  ) +
  guides(
    fill = guide_colorbar(
      direction = "horizontal", barwidth = unit(7.5, "cm"), barheight = unit(0.42, "cm"),
      title.position = "left", title.vjust = 0.85
    )
  ) +
  labs(
    title = "B) Ülésenkénti átlagos intenzitás és havi jegyzőkönyvi terjedelem (oldalszám)",
    x = "Hónap", y = "Év"
  ) +
  theme_minimal(base_size = 11.5) +
  theme(
    plot.title = element_text(face = "bold", size = 12.2, color = "#0f172a"),
    panel.grid = element_blank(),
    axis.text.x = element_text(face = "bold", size = 10.5, color = "#0f172a"),
    axis.text.y = element_text(face = "bold", size = 11.5, color = "#0f172a"),
    axis.title = element_text(face = "bold", color = "#334155"),
    legend.position = "bottom"
  )

fig_3b <- (p_3b_total / p_3b_avg) +
  plot_annotation(
    title = "3B. A kormányzati munka intenzitási hőtérképe (Hónap × Év, 2010–2012)",
    subtitle = "Kiemelkedik a november–decemberi év végi törvényalkotási hajrá (akár 45+ téma/ülés) és a június–júliusi nyár előtti csúcsidőszak",
    caption = base_caption,
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15, color = "#0f172a"),
      plot.subtitle = element_text(size = 10.5, color = "#475569", margin = margin(b = 8)),
      plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0),
      plot.margin = margin(12, 14, 10, 12)
    )
  )
save_both(fig_3b, "fig_3b_honap_ev_hoterkep", 15.5, 9.2)

cat("\n[✓] Mind a 6 elemző diagram sikeresen elkészült!\n")
