import numpy as np
from scipy import stats

# Packet-level recall across the 15 flawed packets (common denominators 32 and 96).
single_pass = np.array([32,32,32,32,32,32,32,32,31,32,28,32,32,32,32]) / 32
four_pass = np.array([32,32,32,32,32,32,32,32,32,32,28,32,32,32,32]) / 32
other_grouped = np.array([[0,0,0,0,0,0,0,0,-4,0,-8,0,0,0,0],[0,0,0,0,0,0,0,0,-4,0,-4,0,0,0,0]]) / 32
literal_single = np.array([76,64,45,48,48,90,84,48,18,32,48,12,44,42,33]) / 96
literal_four = np.array([96,80,48,48,60,96,96,72,36,32,48,48,48,48,36]) / 96
other_literal = np.array([[-32,0,-12,0,0,0,-32,-24,0,-16,-12,0,0,-48,-12],[0,-16,-12,0,12,0,0,0,-12,-16,-12,0,-16,0,0]]) / 96
for label, one, four, others, expected in [
    ("grouped_terms", single_pass, four_pass, other_grouped, [99.0, 99.2, 0.21, 1.00, 0.493]),
    ("exact_keywords", literal_single, literal_four, other_literal, [50.8, 61.9, 11.11, 3.94, 0.004])]:
    differences = np.vstack((four - one, others))
    se = differences.std(axis=1, ddof=1) / np.sqrt(15)
    t_stat = differences.mean(axis=1) / se
    p_raw = 2 * stats.t.sf(np.abs(t_stat), df=14)
    order = np.argsort(p_raw)
    holm_p = np.maximum.accumulate(p_raw[order] * [3, 2, 1])[np.argsort(order)]
    summary = [round(100*one.mean(), 1), round(100*four.mean(), 1), round(100*differences[0].mean(), 2), round(t_stat[0], 2), round(holm_p[0], 3)]
    assert np.allclose(summary, expected)
    print(label, summary)
