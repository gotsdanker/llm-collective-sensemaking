##############################################################################
# Analysis Script
# "Regulating Collective Sensemaking Under Uncertainty"
#
# Reproduces all reported results, tables, and figures.
# Input:  data/session_level.csv, data/round_level.csv
# Output: figures/ directory, console output
##############################################################################

library(dplyr)
library(tidyr)
library(ggplot2)
library(survival)
library(survminer)
library(car)        # Type II ANOVA
library(effsize)    # Cohen's d

# --- Setup ---
dir.create("figures", showWarnings = FALSE)

d  <- read.csv("data/session_level.csv", stringsAsFactors = FALSE)
rd <- read.csv("data/round_level.csv",   stringsAsFactors = FALSE)

d$leadership         <- factor(d$leadership,
                               levels = c("none","democratic","authoritarian","charismatic"))
d$uncertainty_level   <- factor(d$uncertainty_level, levels = c("LOW","HIGH"))

cat("N =", nrow(d), "sessions\n")
cat("Cell sizes:\n")
print(table(d$uncertainty_level, d$leadership))

##############################################################################
# TABLE 1: Cell-Level Descriptive Statistics
##############################################################################

cat("\n", strrep("=", 60), "\n TABLE 1: Cell-level descriptives\n", strrep("=", 60), "\n")

tbl1 <- d %>%
  group_by(uncertainty_level, leadership) %>%
  summarise(
    n              = n(),
    closure_rate   = mean(event_observed),
    acceptance_M   = mean(acceptance_final_mean),
    acceptance_SD  = sd(acceptance_final_mean),
    ttc_M          = mean(time_to_closure[event_observed == 1]),
    ttc_SD         = sd(time_to_closure[event_observed == 1]),
    n_closed       = sum(event_observed),
    n_censored     = sum(censored),
    .groups = "drop"
  )
print(as.data.frame(tbl1), row.names = FALSE)

##############################################################################
# CLOSURE RATES: Chi-square and Fisher's Exact Tests
##############################################################################

cat("\n", strrep("=", 60), "\n CLOSURE RATES\n", strrep("=", 60), "\n")

# Overall chi-square: leadership × closure
ct <- table(d$leadership, d$event_observed)
chi <- chisq.test(ct)
n  <- nrow(d)
V  <- sqrt(chi$statistic / (n * (min(dim(ct)) - 1)))
cat(sprintf("Overall χ²(%d) = %.2f, p = %.4f, Cramér's V = %.2f\n",
            chi$parameter, chi$statistic, chi$p.value, V))

# Fisher's exact: authoritarian vs none under LOW
low <- d %>% filter(uncertainty_level == "LOW")
ft  <- fisher.test(table(low$leadership %in% "authoritarian", low$event_observed))
cat(sprintf("\nFisher's exact (auth vs rest, LOW): OR = %.2f, p = %.3f\n",
            ft$estimate, ft$p.value))

# Pairwise: auth vs none, LOW
low_an <- low %>% filter(leadership %in% c("authoritarian", "none"))
ft2    <- fisher.test(table(low_an$leadership, low_an$event_observed))
cat(sprintf("Fisher's exact (auth vs none, LOW): OR = %.2f, p = %.3f\n",
            ft2$estimate, ft2$p.value))

# Print rates by cell
cat("\nClosure rates by cell:\n")
print(d %>%
        group_by(uncertainty_level, leadership) %>%
        summarise(rate = sprintf("%.1f%%", mean(event_observed)*100),
                  n = n(), .groups = "drop") %>%
        pivot_wider(names_from = leadership, values_from = c(rate, n)))

##############################################################################
# FIGURE 1: Kaplan-Meier Survival Curves
##############################################################################

cat("\n", strrep("=", 60), "\n FIGURE 1: Survival Curves\n", strrep("=", 60), "\n")

surv_obj <- Surv(time = d$time_to_closure, event = d$event_observed)
fit      <- survfit(surv_obj ~ leadership, data = d)

p1 <- ggsurvplot(fit, data = d,
                 pval = TRUE, conf.int = TRUE,
                 risk.table = TRUE,
                 palette = c("#999999", "#2166AC", "#B2182B", "#4DAF4A"),
                 legend.labs = c("None", "Democratic", "Authoritarian", "Charismatic"),
                 xlab = "Round", ylab = "Proportion still deliberating",
                 title = "Figure 1. Kaplan–Meier survival curves by leadership condition",
                 ggtheme = theme_minimal(base_size = 12))

ggsave("figures/fig1_km_survival.png", print(p1), width = 8, height = 6, dpi = 300)
cat("Saved: figures/fig1_km_survival.png\n")

# Log-rank test
lr <- survdiff(surv_obj ~ leadership, data = d)
cat(sprintf("Log-rank test: χ²(%.0f) = %.2f, p = %.4f\n",
            lr$df, lr$chisq, 1 - pchisq(lr$chisq, lr$df)))

##############################################################################
# FINAL ACCEPTANCE: Two-Way ANOVA (Type II)
##############################################################################

cat("\n", strrep("=", 60), "\n ACCEPTANCE: Two-way ANOVA\n", strrep("=", 60), "\n")

model <- lm(acceptance_final_mean ~ uncertainty_level * leadership, data = d)
aov2  <- Anova(model, type = "II")
print(aov2)

# Eta-squared
ss_total <- sum(aov2$`Sum Sq`)
cat("\nEffect sizes (η²):\n")
for (term in rownames(aov2)) {
  if (term != "Residuals") {
    eta2 <- aov2[term, "Sum Sq"] / ss_total
    cat(sprintf("  %-35s η² = %.3f\n", term, eta2))
  }
}

##############################################################################
# FIGURE 2: Interaction Plot (Uncertainty × Leadership on Acceptance)
##############################################################################

cat("\n", strrep("=", 60), "\n FIGURE 2: Interaction Plot\n", strrep("=", 60), "\n")

cell_means <- d %>%
  group_by(uncertainty_level, leadership) %>%
  summarise(M  = mean(acceptance_final_mean),
            SE = sd(acceptance_final_mean) / sqrt(n()),
            .groups = "drop")

p2 <- ggplot(cell_means,
             aes(x = uncertainty_level, y = M, color = leadership, group = leadership)) +
  geom_point(size = 3, position = position_dodge(0.2)) +
  geom_line(position = position_dodge(0.2)) +
  geom_errorbar(aes(ymin = M - SE, ymax = M + SE),
                width = 0.1, position = position_dodge(0.2)) +
  scale_color_manual(values = c("none" = "#999999", "democratic" = "#2166AC",
                                "authoritarian" = "#B2182B", "charismatic" = "#4DAF4A"),
                     labels = c("None", "Democratic", "Authoritarian", "Charismatic")) +
  labs(x = "Uncertainty", y = "Mean Final Acceptance",
       color = "Leadership",
       title = "Figure 2. Uncertainty × Leadership interaction on final acceptance") +
  ylim(0.6, 1.0) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "bottom")

ggsave("figures/fig2_interaction_acceptance.png", p2, width = 7, height = 5, dpi = 300)
cat("Saved: figures/fig2_interaction_acceptance.png\n")

##############################################################################
# PAIRWISE CONTRASTS: Welch's t-tests with Cohen's d
##############################################################################

cat("\n", strrep("=", 60), "\n PAIRWISE CONTRASTS (vs. none baseline)\n", strrep("=", 60), "\n")

for (unc in c("LOW", "HIGH")) {
  cat(sprintf("\n--- %s uncertainty ---\n", unc))
  sub  <- d %>% filter(uncertainty_level == unc)
  base <- sub %>% filter(leadership == "none") %>% pull(acceptance_final_mean)

  for (lead in c("democratic", "authoritarian", "charismatic")) {
    comp <- sub %>% filter(leadership == lead) %>% pull(acceptance_final_mean)
    tt   <- t.test(comp, base, var.equal = FALSE)
    cd   <- cohen.d(comp, base, pooled = TRUE)
    cat(sprintf("  %s vs none: M=%.3f vs %.3f, Δ=%+.3f, t(%.1f)=%.2f, p=%.3f, d=%+.2f\n",
                lead, mean(comp), mean(base),
                mean(comp) - mean(base),
                tt$parameter, tt$statistic, tt$p.value,
                cd$estimate))
  }
}

##############################################################################
# TIME-TO-CLOSURE: ANOVA on closed sessions
##############################################################################

cat("\n", strrep("=", 60), "\n TIME-TO-CLOSURE: ANOVA (closed sessions only)\n", strrep("=", 60), "\n")

closed <- d %>% filter(event_observed == 1)
cat(sprintf("n = %d closed sessions\n", nrow(closed)))

model_ttc <- lm(time_to_closure ~ uncertainty_level * leadership, data = closed)
aov_ttc   <- Anova(model_ttc, type = "II")
print(aov_ttc)

ss_total_ttc <- sum(aov_ttc$`Sum Sq`)
cat("\nEffect sizes (η²):\n")
for (term in rownames(aov_ttc)) {
  if (term != "Residuals") {
    eta2 <- aov_ttc[term, "Sum Sq"] / ss_total_ttc
    cat(sprintf("  %-35s η² = %.3f\n", term, eta2))
  }
}

##############################################################################
# FIGURE 3: Scatter — Time-to-Closure vs. Acceptance (closed only)
##############################################################################

cat("\n", strrep("=", 60), "\n FIGURE 3: Closure–Acceptance Scatter\n", strrep("=", 60), "\n")

r_test <- cor.test(closed$time_to_closure, closed$acceptance_final_mean)
cat(sprintf("Pearson r = %.2f, p = %.4f, n = %d\n",
            r_test$estimate, r_test$p.value, nrow(closed)))

p3 <- ggplot(closed,
             aes(x = time_to_closure, y = acceptance_final_mean,
                 color = leadership, shape = uncertainty_level)) +
  geom_jitter(size = 2.5, alpha = 0.7, width = 0.2, height = 0) +
  geom_smooth(method = "lm", se = TRUE, color = "black", linewidth = 0.5,
              linetype = "dashed", alpha = 0.15) +
  scale_color_manual(values = c("none" = "#999999", "democratic" = "#2166AC",
                                "authoritarian" = "#B2182B", "charismatic" = "#4DAF4A"),
                     labels = c("None", "Democratic", "Authoritarian", "Charismatic")) +
  scale_shape_manual(values = c("LOW" = 16, "HIGH" = 17),
                     labels = c("Low", "High")) +
  labs(x = "Time to Closure (round)", y = "Final Acceptance",
       color = "Leadership", shape = "Uncertainty",
       title = "Figure 3. Relationship between closure timing and acceptance") +
  annotate("text", x = 14, y = 0.95,
           label = sprintf("r = %.2f, p = %.3f", r_test$estimate, r_test$p.value),
           size = 4) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "bottom")

ggsave("figures/fig3_scatter_acceptance_ttc.png", p3, width = 7, height = 5, dpi = 300)
cat("Saved: figures/fig3_scatter_acceptance_ttc.png\n")

##############################################################################
# S6: ROBUSTNESS CHECK — BALANCED DESIGN (N = 144)
##############################################################################

cat("\n", strrep("=", 60), "\n S6: ROBUSTNESS CHECK (Balanced, N = 144)\n", strrep("=", 60), "\n")

# Select first 18 per cell by run_idx
bal <- d %>%
  group_by(uncertainty_level, leadership) %>%
  slice_min(order_by = run_idx, n = 18) %>%
  ungroup()

cat(sprintf("Balanced N = %d\n", nrow(bal)))
cat("Balanced cell sizes:\n")
print(table(bal$uncertainty_level, bal$leadership))

# --- S6.1: Closure rates ---
cat("\n--- S6 Closure rates ---\n")
ct_bal <- table(bal$leadership, bal$event_observed)
chi_bal <- chisq.test(ct_bal)
V_bal <- sqrt(chi_bal$statistic / (nrow(bal) * (min(dim(ct_bal)) - 1)))
cat(sprintf("χ²(%d) = %.2f, p = %.4f, V = %.2f\n",
            chi_bal$parameter, chi_bal$statistic, chi_bal$p.value, V_bal))

# Fisher's: auth vs none, LOW
low_bal <- bal %>% filter(uncertainty_level == "LOW",
                          leadership %in% c("authoritarian", "none"))
ft_bal  <- fisher.test(table(low_bal$leadership, low_bal$event_observed))
cat(sprintf("Fisher (auth vs none, LOW): OR = %.2f, p = %.3f\n",
            ft_bal$estimate, ft_bal$p.value))

# --- S6.2: Acceptance ANOVA ---
cat("\n--- S6 Acceptance ANOVA ---\n")
model_bal <- lm(acceptance_final_mean ~ uncertainty_level * leadership, data = bal)
aov_bal   <- Anova(model_bal, type = "II")
print(aov_bal)
ss_tot_bal <- sum(aov_bal$`Sum Sq`)
for (term in rownames(aov_bal)) {
  if (term != "Residuals") {
    cat(sprintf("  %-35s η² = %.3f\n", term,
                aov_bal[term, "Sum Sq"] / ss_tot_bal))
  }
}

# --- S6.3: Auth vs none, LOW ---
cat("\n--- S6 Auth vs None (LOW) ---\n")
auth_bal <- bal %>% filter(uncertainty_level == "LOW", leadership == "authoritarian") %>%
  pull(acceptance_final_mean)
none_bal <- bal %>% filter(uncertainty_level == "LOW", leadership == "none") %>%
  pull(acceptance_final_mean)

tt_bal <- t.test(auth_bal, none_bal, var.equal = FALSE)
cd_bal <- cohen.d(auth_bal, none_bal, pooled = TRUE)
cat(sprintf("Auth: M=%.3f, SD=%.3f; None: M=%.3f, SD=%.3f\n",
            mean(auth_bal), sd(auth_bal), mean(none_bal), sd(none_bal)))
cat(sprintf("Δ = %.3f, t(%.1f) = %.2f, p = %.3f, d = %.2f\n",
            mean(auth_bal) - mean(none_bal),
            tt_bal$parameter, tt_bal$statistic, tt_bal$p.value,
            cd_bal$estimate))

# --- S6.4: Closure–acceptance correlation ---
cat("\n--- S6 Closure–acceptance correlation ---\n")
closed_bal <- bal %>% filter(event_observed == 1)
r_bal <- cor.test(closed_bal$time_to_closure, closed_bal$acceptance_final_mean)
cat(sprintf("r = %.2f, p = %.3f, n = %d\n",
            r_bal$estimate, r_bal$p.value, nrow(closed_bal)))

# --- S6.5: TTC ANOVA ---
cat("\n--- S6 Time-to-closure ANOVA (closed) ---\n")
model_ttc_bal <- lm(time_to_closure ~ uncertainty_level * leadership, data = closed_bal)
aov_ttc_bal   <- Anova(model_ttc_bal, type = "II")
print(aov_ttc_bal)
ss_ttc_bal <- sum(aov_ttc_bal$`Sum Sq`)
for (term in rownames(aov_ttc_bal)) {
  if (term != "Residuals") {
    cat(sprintf("  %-35s η² = %.3f\n", term,
                aov_ttc_bal[term, "Sum Sq"] / ss_ttc_bal))
  }
}

##############################################################################
# SUMMARY
##############################################################################

cat("\n", strrep("=", 60), "\n SUMMARY OF KEY STATISTICS\n", strrep("=", 60), "\n")
cat("                                     Full (N=192)   Balanced (N=144)\n")
cat(sprintf("Leadership η² (acceptance):          %.3f          %.3f\n",
            aov2["leadership", "Sum Sq"] / ss_total,
            aov_bal["leadership", "Sum Sq"] / ss_tot_bal))
cat(sprintf("Leadership η² (TTC):                 %.3f          %.3f\n",
            aov_ttc["leadership", "Sum Sq"] / ss_total_ttc,
            aov_ttc_bal["leadership", "Sum Sq"] / ss_ttc_bal))
cat(sprintf("Auth vs none, LOW (d):               %.2f           %.2f\n",
            cohen.d(
              d %>% filter(uncertainty_level=="LOW", leadership=="authoritarian") %>%
                pull(acceptance_final_mean),
              d %>% filter(uncertainty_level=="LOW", leadership=="none") %>%
                pull(acceptance_final_mean),
              pooled=TRUE)$estimate,
            cd_bal$estimate))
cat(sprintf("Closure–acceptance r:                %.2f           %.2f\n",
            r_test$estimate, r_bal$estimate))

cat("\nDone. All figures saved to figures/\n")
