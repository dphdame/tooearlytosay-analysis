import numpy as np
from scipy.special import roots_legendre, roots_hermite, expit

sigma_O, sigma_A, rho, sigma_gamma = 6.0, 5.54, 0.889, 5.08  # printed in Table 3
# Hermite nodes integrate the two correlated provider tastes.
x, w = roots_hermite(240)
x, w = x * np.sqrt(2), w / np.sqrt(np.pi)
common = np.sqrt((1 + rho) / 2) * x[:, None]
difference = np.sqrt((1 - rho) / 2) * x[None, :]
taste_O = sigma_O * (common + difference)
taste_A = sigma_A * (common - difference)
y, v = roots_legendre(12)
quarters = [('2024Q2', -16.0, -18.0, -4.10, (4.86, 89.8)),
            ('2026Q1', -12.1, -14.3, -6.44, (2.55, 74.8))]
for quarter, delta_O, delta_A, Gamma, target in quarters:
    # Legendre panels for the pair shock, split where net synergy crosses zero.
    edges = np.unique(np.r_[np.arange(-10, 10.01, .5), -Gamma / sigma_gamma])
    z = (edges[:-1, None] + edges[1:, None]) / 2 + np.diff(edges)[:, None] * y / 2
    density = np.exp(-z*z/2) / np.sqrt(2*np.pi)
    weights = (np.diff(edges)[:, None] * v / 2 * density).ravel()
    net = Gamma + sigma_gamma * z.ravel()
    O, A = delta_O + taste_O, delta_A + taste_A
    index = (O + A - np.logaddexp(0, np.logaddexp(O, A))).ravel()
    # Weight each net interaction by how likely consumers are to buy the pair.
    buyer_weight = (w[:, None] * w[None, :]).ravel() @ expit(index[:, None] + net)
    mass = buyer_weight * weights
    buyer_mean = mass @ net / mass.sum()
    positive_share = 100 * mass[net > 0].sum() / mass.sum()
    print(f'{quarter}: {buyer_mean:.2f} utils, {positive_share:.1f}% positive')
    assert (round(buyer_mean, 2), round(positive_share, 1)) == target
