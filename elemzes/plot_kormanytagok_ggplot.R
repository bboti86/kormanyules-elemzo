#!/usr/bin/env Rscript
# Kormánytagok (személy + tisztség) ülésenként behozott témái (2010–2012)
# 1. diagram: Csak egyéni előterjesztések
# 2. diagram: Összes (egyéni + közös/társ-) előterjesztés
# R + ggplot2 + viridis + patchwork + ragg + svglite

suppressPackageStartupMessages({
  library(ggplot2)
  library(dplyr)
  library(tidyr)
  library(readr)
  library(viridis)
  library(patchwork)
  library(scales)
  library(ragg)
  library(svglite)
})

args <- commandArgs(trailingOnly = TRUE)
matrix_csv  <- if (length(args) >= 1) args[1] else "elemzes/kormanytagok_ulesenkent.csv"
summary_csv <- if (length(args) >= 2) args[2] else "elemzes/kormanytagok_osszesito.csv"
out_dir     <- if (length(args) >= 3) args[3] else "elemzes"

mat <- read_csv(matrix_csv, show_col_types = FALSE) %>%
  mutate(
    start_date = as.Date(start_date),
    in_office  = as.logical(in_office),
    month_num  = format(start_date, "%m")
  )

sum_df <- read_csv(summary_csv, show_col_types = FALSE)

# Egységes Y-tengely sorrend mindkét diagramon (összes előterjesztés szerint csökkenő, alul az 'egyéb')
sum_df <- sum_df %>%
  mutate(is_other = member_key == "kormanybiztos_egyeb") %>%
  arrange(is_other, desc(all_total), desc(solo_total))

ordered_labels <- rev(sum_df$member_label)

mat <- mat %>%
  mutate(
    member_f = factor(member_label, levels = ordered_labels),
    meet_f   = factor(meeting_index, levels = sort(unique(meeting_index)))
  )

# Évenkénti fejléc az ülésszámmal
year_counts <- mat %>%
  distinct(year, meeting_index) %>%
  count(year, name = "n_m") %>%
  mutate(year_facet = paste0(year, "  (", n_m, " kormányülés)"))

mat <- mat %>% left_join(year_counts, by = "year")
mat$year_facet <- factor(mat$year_facet, levels = year_counts$year_facet)

# Hónapok első ülésének megkeresése az X-tengely felirataihoz
hu_months <- c(
  "01" = "Jan.", "02" = "Febr.", "03" = "Márc.", "04" = "Ápr.",
  "05" = "Máj.", "06" = "Jún.",  "07" = "Júl.",  "08" = "Aug.",
  "09" = "Szept.", "10" = "Okt.", "11" = "Nov.", "12" = "Dec."
)

month_ticks <- mat %>%
  distinct(year, year_facet, meeting_index, meet_f, start_date, month_num) %>%
  arrange(meeting_index) %>%
  group_by(year, month_num) %>%
  slice_head(n = 1) %>%
  ungroup() %>%
  # 2010. május 31. egyetlen napos csonka hónap közvetlenül jún. 5. előtt: elkerüljük a címkeütközést
  filter(!(year == 2010 & month_num == "05")) %>%
  mutate(lbl = hu_months[month_num])

tick_breaks <- as.character(month_ticks$meeting_index)
tick_labels <- setNames(month_ticks$lbl, tick_breaks)

render_member_diagram <- function(mode = c("solo", "all"), out_png, out_svg) {
  mode <- match.arg(mode)

  plot_df <- mat %>%
    mutate(
      val = if (mode == "solo") solo_count else total_count
    )

  cell_max <- max(plot_df$val, na.rm = TRUE)
  label_threshold <- max(14, ceiling(cell_max * 0.58))

  df_out_office <- plot_df %>% filter(!in_office)
  df_zero       <- plot_df %>% filter(in_office & val == 0)
  df_pos        <- plot_df %>% filter(val > 0)
  df_num_lbl    <- df_pos %>%
    filter(val >= label_threshold) %>%
    mutate(txt_col = ifelse(sqrt(val) / sqrt(cell_max) > 0.62, "#0f172a", "#ffffff"))

  p_heat <- ggplot(plot_df, aes(x = meet_f, y = member_f)) +
    # 1. Megbízatáson kívüli időszak (halvány palaszürke sáv)
    geom_tile(
      data = df_out_office,
      fill = "#cbd5e1", color = "#cbd5e1", alpha = 0.65, linewidth = 0.08
    ) +
    # 2. Hivatalban volt, de 0 téma az adott ülésen
    geom_tile(
      data = df_zero,
      fill = "#ffffff", color = "#e2e8f0", linewidth = 0.14
    ) +
    # 3. Behozott témák száma >= 1 (viridis színskála)
    geom_tile(
      data = df_pos,
      aes(fill = val),
      color = "#ffffff", linewidth = 0.14
    ) +
    # Csak a legkiemelkedőbb csúcscellák számszerű feliratozása
    geom_text(
      data = df_num_lbl,
      aes(label = val, color = I(txt_col)),
      size = 1.95, fontface = "bold"
    ) +
    facet_grid(. ~ year_facet, scales = "free_x", space = "free_x") +
    scale_x_discrete(
      breaks = tick_breaks,
      labels = function(x) tick_labels[x],
      expand = expansion(mult = c(0, 0))
    ) +
    scale_y_discrete(
      limits = ordered_labels,
      drop = FALSE,
      expand = expansion(mult = c(0, 0))
    ) +
    scale_fill_viridis_c(
      name = if (mode == "solo") "Egyéni témák száma az ülésen (db):" else "Összes téma száma az ülésen (db):",
      option = "viridis",
      trans = "sqrt",
      limits = c(1, cell_max),
      breaks = unique(c(1, pretty(c(2, cell_max), n = 5)))
    ) +
    guides(
      fill = guide_colorbar(
        direction = "horizontal",
        barwidth = unit(8.5, "cm"), barheight = unit(0.42, "cm"),
        title.position = "left", title.vjust = 0.85,
        label.position = "bottom",
        order = 1
      )
    ) +
    labs(
      x = "Kormányülések időrendben (a hónapok első ülése jelölve)",
      y = NULL
    ) +
    theme_minimal(base_size = 11) +
    theme(
      strip.background = element_rect(fill = "#0f172a", color = "#0f172a"),
      strip.text = element_text(color = "white", face = "bold", size = 10.5, margin = margin(5, 6, 5, 6)),
      panel.spacing.x = unit(0.28, "cm"),
      panel.border = element_rect(color = "#94a3b8", fill = NA, linewidth = 0.5),
      panel.grid = element_blank(),
      axis.text.y = element_text(color = "#0f172a", face = "bold", size = 9.5, hjust = 1),
      axis.text.x = element_text(color = "#334155", face = "bold", size = 8.5, angle = 45, hjust = 1, vjust = 1),
      axis.ticks.x = element_line(color = "#64748b", linewidth = 0.35),
      axis.ticks.length.x = unit(0.12, "cm"),
      axis.title.x = element_text(color = "#334155", face = "bold", size = 10, margin = margin(t = 6)),
      plot.margin = margin(t = 6, r = 4, b = 4, l = 6)
    )

  # Jobb oldali összesítő sávdiagram egységes fejléc-stílussal és azonos Y-sorrenddel
  bar_df <- sum_df %>%
    mutate(
      member_f = factor(member_label, levels = ordered_labels),
      bar_facet = if (mode == "solo") "2010–2012 egyéni" else "Egyéni + közös"
    )

  if (mode == "solo") {
    x_lim_bar <- max(bar_df$solo_total, na.rm = TRUE) * 1.25
    p_bar <- ggplot(bar_df, aes(x = solo_total, y = member_f)) +
      geom_col(aes(fill = solo_total), width = 0.68, color = "#0f172a", linewidth = 0.28, show.legend = FALSE) +
      geom_text(
        aes(label = solo_total),
        hjust = -0.2, size = 3.05, fontface = "bold", color = "#0f172a"
      ) +
      facet_grid(. ~ bar_facet) +
      scale_fill_viridis_c(option = "viridis", begin = 0.15, end = 0.90) +
      scale_x_continuous(limits = c(0, x_lim_bar), expand = expansion(mult = c(0, 0.02))) +
      scale_y_discrete(limits = ordered_labels, drop = FALSE, expand = expansion(mult = c(0, 0))) +
      labs(x = "Összes egyéni (db)", y = NULL)
  } else {
    x_lim_bar <- max(bar_df$all_total, na.rm = TRUE) * 1.36
    bar_long <- bar_df %>%
      select(member_f, bar_facet, solo_total, joint_total, all_total) %>%
      pivot_longer(cols = c(solo_total, joint_total), names_to = "kind", values_to = "cnt") %>%
      mutate(
        kind = factor(kind, levels = c("joint_total", "solo_total"))
      )

    p_bar <- ggplot(bar_long, aes(x = cnt, y = member_f, fill = kind)) +
      geom_col(width = 0.68, color = "#0f172a", linewidth = 0.26) +
      geom_text(
        data = bar_df,
        aes(
          x = all_total, y = member_f,
          label = ifelse(joint_total > 0, paste0(all_total, " (+", joint_total, ")"), as.character(all_total))
        ),
        inherit.aes = FALSE,
        hjust = -0.08, size = 2.9, fontface = "bold", color = "#0f172a"
      ) +
      facet_grid(. ~ bar_facet) +
      scale_fill_manual(
        name = "Összesítő sáv:",
        breaks = c("solo_total", "joint_total"),
        values = c("solo_total" = "#21918c", "joint_total" = "#fde725"),
        labels = c("solo_total" = "Egyéni előterjesztés", "joint_total" = "Társ-előterjesztés (+)")
      ) +
      scale_x_continuous(limits = c(0, x_lim_bar), expand = expansion(mult = c(0, 0.02))) +
      scale_y_discrete(limits = ordered_labels, drop = FALSE, expand = expansion(mult = c(0, 0))) +
      guides(fill = guide_legend(direction = "horizontal", title.position = "left", order = 2)) +
      labs(x = "Összes téma (db)", y = NULL)
  }

  p_bar <- p_bar +
    theme_minimal(base_size = 11) +
    theme(
      strip.background = element_rect(fill = "#1e293b", color = "#1e293b"),
      strip.text = element_text(color = "white", face = "bold", size = 10.2, margin = margin(5, 6, 5, 6)),
      panel.border = element_rect(color = "#94a3b8", fill = NA, linewidth = 0.5),
      panel.background = element_rect(fill = "#ffffff", color = NA),
      panel.grid.major.y = element_blank(),
      panel.grid.minor = element_blank(),
      panel.grid.major.x = element_line(color = "#e2e8f0", linewidth = 0.4),
      axis.text.y = element_blank(),
      axis.text.x = element_text(color = "#334155", size = 8.8),
      axis.title.x = element_text(color = "#334155", face = "bold", size = 9.6, margin = margin(t = 6)),
      plot.margin = margin(t = 6, r = 10, b = 4, l = 2)
    )

  main_title <- if (mode == "solo") {
    "1. Kormánytagok EGYÉNI előterjesztései kormányülésenként (2010–2012)"
  } else {
    "2. Kormánytagok ÖSSZES (egyéni + közös) előterjesztése kormányülésenként (2010–2012)"
  }

  main_sub <- if (mode == "solo") {
    paste0(
      "Csak az egyetlen előterjesztő által jegyzett témák  •  Személy és tisztség szerint bontva  •  ",
      "Szürke sáv: megbízatáson kívüli időszak (pl. minisztercsere)"
    )
  } else {
    paste0(
      "Minden érintett kormánytagnál beszámítva a több tárca által közösen jegyzett témákat is  •  ",
      "Szürke sáv: megbízatáson kívüli időszak"
    )
  }

  combined <- (p_heat + p_bar + plot_layout(widths = c(4.35, 1.15), guides = "collect")) +
    plot_annotation(
      title = main_title,
      subtitle = main_sub,
      caption = paste0(
        "Forrás: kormany.hu – Kormányülések összefoglalói (2010–2012, 126 ülés)  |  ",
        "Számok a cellákban: >= ", label_threshold, " téma egy ülésen  |  Feldolgozás: Tesseract OCR + R (ggplot2, viridis, patchwork)"
      ),
      theme = theme(
        plot.background = element_rect(fill = "#f8fafc", color = NA),
        plot.title = element_text(face = "bold", size = 15.5, color = "#0f172a", margin = margin(t = 6, b = 4)),
        plot.subtitle = element_text(size = 10.5, color = "#475569", margin = margin(b = 8)),
        plot.caption = element_text(size = 8.8, color = "#64748b", hjust = 0, margin = margin(t = 8)),
        legend.position = "bottom",
        legend.box = "horizontal",
        legend.spacing.x = unit(0.8, "cm"),
        legend.background = element_rect(fill = "#f8fafc", color = NA),
        legend.title = element_text(face = "bold", size = 9.5, color = "#1e293b"),
        legend.text = element_text(size = 9, color = "#334155"),
        plot.margin = margin(12, 14, 10, 12)
      )
    )

  n_members <- length(ordered_labels)
  fig_h <- max(7.6, 2.9 + n_members * 0.44)

  dir.create(dirname(out_png), recursive = TRUE, showWarnings = FALSE)
  agg_png(out_png, width = 18.0, height = fig_h, units = "in", res = 220)
  print(combined)
  invisible(dev.off())

  svglite(out_svg, width = 18.0, height = fig_h)
  print(combined)
  invisible(dev.off())

  cat(sprintf("[✓] %s diagram mentve: %s (%.1f x %.1f in)\n", toupper(mode), out_png, 18.0, fig_h))
}

render_member_diagram(
  "solo",
  file.path(out_dir, "kormanytagok_egyeni_2010_2012.png"),
  file.path(out_dir, "kormanytagok_egyeni_2010_2012.svg")
)

render_member_diagram(
  "all",
  file.path(out_dir, "kormanytagok_osszes_2010_2012.png"),
  file.path(out_dir, "kormanytagok_osszes_2010_2012.svg")
)
