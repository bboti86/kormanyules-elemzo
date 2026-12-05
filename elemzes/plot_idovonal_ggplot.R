#!/usr/bin/env Rscript
# Kormányülések idővonala és ülésenként tárgyalt témák eloszlása (2010–2012)
# R + ggplot2 + viridis + geom_violin + ggbeeswarm + patchwork

suppressPackageStartupMessages({
  library(ggplot2)
  library(dplyr)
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
csv_path <- if (length(args) >= 1) args[1] else "elemzes/kormanyulesek_2010_2012_temak.csv"
out_png  <- if (length(args) >= 2) args[2] else "elemzes/kormanyulesek_idovonal_2010_2012.png"
out_svg  <- if (length(args) >= 3) args[3] else "elemzes/kormanyulesek_idovonal_2010_2012.svg"

df <- read_csv(csv_path, show_col_types = FALSE) %>%
  mutate(
    start_date   = as.Date(start_date),
    end_date     = as.Date(end_date),
    is_multi_day = as.logical(is_multi_day),
    # 2012 szökőév (van febr. 29-i ülés!), így 2012-re vetítjük a közös Jan–Dec tengelyt
    mmdd         = format(start_date, "%m-%d"),
    cal_date     = as.Date(paste0("2012-", mmdd))
  ) %>%
  group_by(year, cal_date) %>%
  mutate(
    same_day_n = n(),
    same_day_i = row_number(),
    plot_date  = cal_date + ifelse(same_day_n > 1, (same_day_i - (same_day_n + 1) / 2) * 1.4, 0)
  ) %>%
  ungroup()

global_max <- max(df$topics_count, na.rm = TRUE)
y_max      <- ceiling(global_max * 1.24 / 5) * 5
y_breaks   <- pretty(c(0, global_max), n = 5)
y_breaks   <- y_breaks[y_breaks <= y_max]

hu_months <- c(
  "01" = "Jan.", "02" = "Febr.", "03" = "Márc.", "04" = "Ápr.",
  "05" = "Máj.", "06" = "Jún.",  "07" = "Júl.",  "08" = "Aug.",
  "09" = "Szept.", "10" = "Okt.", "11" = "Nov.", "12" = "Dec."
)
month_breaks <- seq(as.Date("2012-01-01"), as.Date("2012-12-01"), by = "1 month")

# Viridis alapszínek az évek hegedűdiagram-kitöltéséhez
year_cols <- viridis(3, begin = 0.22, end = 0.80, option = "D")
names(year_cols) <- c("2010", "2011", "2012")

build_year_row <- function(yr, show_x_labels = FALSE, show_top_titles = FALSE) {
  d_yr <- df %>% filter(year == yr)
  med_val  <- median(d_yr$topics_count)
  mean_val <- mean(d_yr$topics_count)
  sum_val  <- sum(d_yr$topics_count)
  n_meet   <- nrow(d_yr)

  # Kiemelendő csúcsülések (évenként a 3 legtöbb témájú ülés)
  d_top <- d_yr %>%
    arrange(desc(topics_count), start_date) %>%
    slice_head(n = 3) %>%
    mutate(
      short_lbl = paste0(
        as.integer(format(start_date, "%m")), ".",
        format(start_date, "%d"), ". (", topics_count, ")"
      )
    )

  p_time <- ggplot(d_yr, aes(x = plot_date, y = topics_count))

  # 2010-ben a kormányváltás előtti időszak halvány jelölése
  if (yr == 2010) {
    p_time <- p_time +
      annotate(
        "rect",
        xmin = as.Date("2012-01-01"), xmax = as.Date("2012-05-29"),
        ymin = 0, ymax = y_max,
        fill = "#e2e8f0", alpha = 0.45
      ) +
      annotate(
        "text",
        x = as.Date("2012-03-15"), y = y_max * 0.48,
        label = "2010. május 29.: kormányalakítás\n(első közzétett összefoglaló: május 31.)",
        color = "#64748b", size = 3.15, fontface = "italic", lineheight = 1.15
      )
  }

  p_time <- p_time +
    geom_hline(yintercept = 0, color = "#94a3b8", linewidth = 0.5) +
    geom_hline(
      yintercept = med_val, linetype = "dashed",
      color = "#475569", linewidth = 0.45, alpha = 0.75
    ) +
    geom_segment(
      aes(xend = plot_date, y = 0, yend = topics_count, color = topics_count),
      linewidth = 0.9, alpha = 0.88
    ) +
    geom_point(
      aes(fill = topics_count, size = topics_count, shape = is_multi_day),
      color = "#0f172a", stroke = 0.45, alpha = 0.96
    ) +
    geom_text_repel(
      data = d_top,
      aes(label = short_lbl),
      size = 2.95, fontface = "bold", color = "#0f172a",
      bg.color = "white", bg.r = 0.14,
      nudge_y = y_max * 0.08,
      direction = "both",
      box.padding = 0.3,
      segment.color = "#64748b", segment.size = 0.35,
      min.segment.length = 0, seed = 42
    ) +
    annotate(
      "label",
      x = as.Date("2012-01-04"), y = y_max * 0.94,
      hjust = 0, vjust = 1,
      label = paste0(yr, "  •  ", n_meet, " kormányülés  •  összesen ", sum_val, " téma"),
      fill = "#0f172a", color = "white", fontface = "bold",
      size = 3.3, label.size = 0, label.padding = unit(0.28, "lines"),
      label.r = unit(0.2, "lines")
    ) +
    scale_x_date(
      limits = c(as.Date("2012-01-01"), as.Date("2012-12-31")),
      breaks = month_breaks,
      labels = function(x) hu_months[format(x, "%m")],
      expand = expansion(mult = c(0.008, 0.012))
    ) +
    scale_y_continuous(
      breaks = y_breaks,
      expand = expansion(mult = c(0, 0))
    ) +
    coord_cartesian(ylim = c(0, y_max), clip = "on") +
    scale_color_viridis_c(
      option = "viridis", limits = c(1, global_max),
      guide = "none"
    ) +
    scale_fill_viridis_c(
      name = "Tárgyalt témák száma (db):",
      option = "viridis", limits = c(1, global_max),
      breaks = pretty_breaks(n = 6)
    ) +
    scale_size_continuous(range = c(2.3, 4.9), limits = c(1, global_max), guide = "none") +
    scale_shape_manual(
      name = "Ülés típusa:",
      limits = c(FALSE, TRUE),
      drop = FALSE,
      values = c(`FALSE` = 21, `TRUE` = 23),
      labels = c(`FALSE` = "Egynapos ülés", `TRUE` = "Kétnapos ülés")
    ) +
    guides(
      fill = guide_colorbar(
        direction = "horizontal",
        barwidth = unit(7.5, "cm"), barheight = unit(0.42, "cm"),
        title.position = "left", title.vjust = 0.85,
        label.position = "bottom",
        order = 1
      ),
      shape = guide_legend(
        direction = "horizontal",
        title.position = "left",
        override.aes = list(fill = "#21918c", size = 3.6, color = "#0f172a"),
        order = 2
      )
    ) +
    labs(
      title = if (show_top_titles) "Kormányülések idővonala (Január – December)" else NULL,
      x = if (show_x_labels) "Hónap" else NULL,
      y = "Témák száma (db)"
    ) +
    theme_minimal(base_size = 11.5) +
    theme(
      plot.title = element_text(face = "bold", size = 12, color = "#0f172a", margin = margin(b = 6)),
      panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.45),
      panel.grid.major.x = element_line(color = "#e2e8f0", linewidth = 0.4, linetype = "dotted"),
      panel.grid.minor.x = element_blank(),
      panel.grid.major.y = element_line(color = "#e2e8f0", linewidth = 0.45),
      panel.grid.minor.y = element_blank(),
      axis.text.x = if (show_x_labels) element_text(color = "#334155", face = "bold", size = 10, margin = margin(t = 4)) else element_blank(),
      axis.text.y = element_text(color = "#334155", size = 9.5),
      axis.title.x = element_text(color = "#334155", face = "bold", margin = margin(t = 7)),
      axis.title.y = element_text(color = "#334155", face = "bold", size = 10),
      plot.margin = margin(t = 4, r = 6, b = 4, l = 6)
    )

  # Jobb oldali szinkronizált Violin Plot ugyanazon az Y-tengelyen
  v_col <- year_cols[[as.character(yr)]]
  stat_label <- sprintf("%d  •  medián: %.0f  |  átlag: %.1f", yr, med_val, mean_val)

  p_violin <- ggplot(d_yr, aes(x = factor(yr), y = topics_count)) +
    geom_hline(yintercept = 0, color = "#94a3b8", linewidth = 0.5) +
    geom_hline(
      yintercept = med_val, linetype = "dashed",
      color = "#475569", linewidth = 0.45, alpha = 0.75
    ) +
    geom_violin(
      fill = v_col, color = "#1e293b", alpha = 0.36,
      trim = TRUE, adjust = 0.95, linewidth = 0.55, width = 0.78
    ) +
    geom_boxplot(
      width = 0.13, fill = "white", color = "#0f172a",
      alpha = 0.93, outlier.shape = NA, linewidth = 0.45
    ) +
    geom_quasirandom(
      aes(fill = topics_count),
      shape = 21, color = "#0f172a", stroke = 0.35,
      size = 2.2, width = 0.23, alpha = 0.92, show.legend = FALSE
    ) +
    annotate(
      "label",
      x = 1, y = y_max * 0.94,
      vjust = 1,
      label = stat_label,
      fill = "#f1f5f9", color = "#0f172a", fontface = "bold",
      size = 2.95, label.size = 0.25, label.padding = unit(0.24, "lines")
    ) +
    scale_y_continuous(
      breaks = y_breaks,
      expand = expansion(mult = c(0, 0))
    ) +
    coord_cartesian(ylim = c(0, y_max), clip = "on") +
    scale_fill_viridis_c(option = "viridis", limits = c(1, global_max), guide = "none") +
    labs(
      title = if (show_top_titles) "Témaszám eloszlása (Violin plot)" else NULL,
      x = if (show_x_labels) "Sűrűség + medián (boxplot)" else NULL,
      y = NULL
    ) +
    theme_minimal(base_size = 11.5) +
    theme(
      plot.title = element_text(face = "bold", size = 12, color = "#0f172a", hjust = 0.5, margin = margin(b = 6)),
      panel.background = element_rect(fill = "#ffffff", color = "#cbd5e1", linewidth = 0.45),
      panel.grid.major.x = element_blank(),
      panel.grid.major.y = element_line(color = "#e2e8f0", linewidth = 0.45),
      panel.grid.minor.y = element_blank(),
      axis.text.y = element_blank(),
      axis.text.x = element_blank(),
      axis.title.x = element_text(color = "#334155", face = "bold", size = 10, margin = margin(t = 18)),
      plot.margin = margin(t = 4, r = 6, b = 4, l = 2)
    )

  list(time = p_time, violin = p_violin)
}

r2010 <- build_year_row(2010, show_x_labels = FALSE, show_top_titles = TRUE)
r2011 <- build_year_row(2011, show_x_labels = FALSE, show_top_titles = FALSE)
r2012 <- build_year_row(2012, show_x_labels = TRUE,  show_top_titles = FALSE)

combined <- (
  (r2010$time + r2010$violin + plot_layout(widths = c(3.45, 1.15))) /
  (r2011$time + r2011$violin + plot_layout(widths = c(3.45, 1.15))) /
  (r2012$time + r2012$violin + plot_layout(widths = c(3.45, 1.15)))
) +
  plot_layout(guides = "collect") +
  plot_annotation(
    title = "Magyarországi kormányülések idővonala és az ülésenként tárgyalt témák száma (2010–2012)",
    subtitle = paste0(
      "A nyilvánosságra hozott 126 kormányülési összefoglaló alapján  •  ",
      "Szaggatott vonal: évenkénti medián  •  Jobb oldalon: eloszlás (violin plot + boxplot + ülések)"
    ),
    caption = "Forrás: kormany.hu – Kormányülések összefoglalói (2010–2012)  |  Feldolgozás: Tesseract OCR + R (ggplot2, viridis, ggbeeswarm, patchwork)",
    theme = theme(
      plot.background = element_rect(fill = "#f8fafc", color = NA),
      plot.title = element_text(face = "bold", size = 15.5, color = "#0f172a", margin = margin(t = 6, b = 4)),
      plot.subtitle = element_text(size = 10.8, color = "#475569", margin = margin(b = 10)),
      plot.caption = element_text(size = 9, color = "#64748b", hjust = 0, margin = margin(t = 8)),
      legend.position = "bottom",
      legend.box = "horizontal",
      legend.spacing.x = unit(0.8, "cm"),
      legend.background = element_rect(fill = "#f8fafc", color = NA),
      legend.title = element_text(face = "bold", size = 9.8, color = "#1e293b"),
      legend.text = element_text(size = 9.2, color = "#334155"),
      plot.margin = margin(14, 16, 12, 14)
    )
  )

dir.create(dirname(out_png), recursive = TRUE, showWarnings = FALSE)
agg_png(out_png, width = 14.5, height = 9.6, units = "in", res = 220)
print(combined)
invisible(dev.off())

svglite(out_svg, width = 14.5, height = 9.6)
print(combined)
invisible(dev.off())

cat(sprintf("[✓] Diagram elkészült:\n  PNG: %s\n  SVG: %s\n", out_png, out_svg))
