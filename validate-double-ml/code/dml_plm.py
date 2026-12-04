"""
The estimator under test: double/debiased machine learning (DML) for the
partially linear model, and the non-orthogonal ML plug-in it is meant to replace.

Partially linear model:  Y = theta * D + g(X) + e,   D = m(X) + v
theta is the causal parameter we want. g(X) and m(X) are nonlinear nuisance
functions of p = 20 covariates X that we do NOT care about but must control
for. We let a regularized machine-learning model (gradient boosting) estimate
those nuisances.

- naive_plugin: sample-split non-orthogonal ML plug-in (Chernozhukov et al.,
  2018, Section 1.1). Fits a regularized GradientBoostingRegressor fhat(D, X)
  for Y on the auxiliary half of the sample, extracts ghat(X) = fhat(0, X),
  and solves the non-orthogonal moment D'(Y - ghat(X)) / (D'D) on the held-out
  half. Because f0(0, X) = g0(X) exactly, an oracle plug-in recovers theta = 1.0
  with ZERO algebraic inconsistency. With a regularized ML learner, however,
  regularization error in ghat(X) - g0(X) enters the non-orthogonal score at
  first order and biases theta downward (when Cov(m(X), g(X)) < 0), showing
  that sample splitting alone does not eliminate regularization bias.

- dml_plm: residualize BOTH Y and D on X with 5-fold out-of-fold ML
  predictions (cross-fitting), then regress the Y residual on the D residual.
  This is the Neyman-orthogonal, cross-fitted moment of Chernozhukov et al.
  (2018), which removes first-order sensitivity to regularization error.

Both take an explicit rng so the same DGP can be replayed across many draws by
verify_estimator.

Deps: numpy, scikit-learn.
"""
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import KFold


def simulate(true_effect, rng, n=2000, p=20):
    """Confounded treatment: X drives both D and Y through shared nonlinear
    nuisances g(X) and m(X) with negative covariance Cov(m(X), g(X)) < 0.
    X contains every confounder by construction, so a valid estimator can
    recover the planted true_effect."""
    X = rng.normal(size=(n, p))
    g = (
        1.2 * np.sin(X[:, 0])
        + 1.0 * X[:, 1]
        + 0.8 * np.tanh(X[:, 2])
        + 0.4 * X[:, 3] ** 2
    )
    m = -(0.9 * np.sin(X[:, 0]) + 0.8 * X[:, 1] + 0.6 * np.tanh(X[:, 2]))
    D = m + rng.normal(scale=1.0, size=n)
    Y = true_effect * D + g + rng.normal(scale=1.0, size=n)
    return dict(Y=Y, D=D, X=X)


def simulate_omitted_confounder(true_effect, rng, n=2000, p=20):
    """Same model, plus a hidden confounder U ~ N(0, 1) that moves BOTH D and Y
    with coefficient +1.0 and is NOT included in the controls X the estimator
    sees. Identification fails: even cross-fitted DML is biased upward toward
    1.50 here."""
    X = rng.normal(size=(n, p))
    U = rng.normal(size=n)                                          # unobserved confounder
    g = (
        1.2 * np.sin(X[:, 0])
        + 1.0 * X[:, 1]
        + 0.8 * np.tanh(X[:, 2])
        + 0.4 * X[:, 3] ** 2
    )
    m = -(0.9 * np.sin(X[:, 0]) + 0.8 * X[:, 1] + 0.6 * np.tanh(X[:, 2]))
    D = m + 1.0 * U + rng.normal(scale=1.0, size=n)                 # U raises D
    Y = true_effect * D + g + 1.0 * U + rng.normal(scale=1.0, size=n)  # U raises Y
    return dict(Y=Y, D=D, X=X)                                      # U is never returned


def true_g(X):
    """Exact nuisance g0(X) from simulate(), used only to verify that the
    non-orthogonal plug-in moment is unbiased at the oracle g0."""
    return (
        1.2 * np.sin(X[:, 0])
        + 1.0 * X[:, 1]
        + 0.8 * np.tanh(X[:, 2])
        + 0.4 * X[:, 3] ** 2
    )


def oracle_plugin(data):
    """Same non-orthogonal score as naive_plugin, evaluated at exact g0(X).
    Recovers theta = 1.0 with zero algebraic inconsistency, proving that
    naive_plugin's bias comes from ML regularization error rather than an
    inconsistent moment condition."""
    Y, D, X = data["Y"], data["D"], data["X"]
    half = len(Y) // 2
    g0 = true_g(X[half:])
    return float(np.dot(D[half:], Y[half:] - g0) / np.dot(D[half:], D[half:]))


def naive_plugin(data):
    """Sample-split non-orthogonal ML plug-in (Chernozhukov et al., 2018).
    Fits fhat(D, X) -> Y on the first half, evaluates ghat(X) = fhat(0, X) on
    the second half, and computes D'(Y - ghat)/(D'D). Exact at the oracle g0,
    so any bias isolates pure ML regularization error in a non-orthogonal score."""
    Y, D, X = data["Y"], data["D"], data["X"]
    half = len(Y) // 2
    DX_tr = np.column_stack([D[:half], X[:half]])
    model = GradientBoostingRegressor(random_state=0).fit(DX_tr, Y[:half])
    DX0_te = np.column_stack([np.zeros(len(Y) - half), X[half:]])
    ghat = model.predict(DX0_te)
    return float(np.dot(D[half:], Y[half:] - ghat) / np.dot(D[half:], D[half:]))


def dml_plm(data, n_folds=5):
    """Double ML for the partially linear model with 5-fold cross-fitting.
    Orthogonal moment: residualize BOTH Y and D on X with out-of-fold ML
    predictions, then regress Y-resid on D-resid. Returns theta only."""
    Y, D, X = data["Y"], data["D"], data["X"]
    n = len(Y)
    Yres = np.zeros(n)
    Dres = np.zeros(n)
    for tr, te in KFold(n_folds, shuffle=True, random_state=1).split(X):
        ell = GradientBoostingRegressor(random_state=0).fit(X[tr], Y[tr])   # E[Y|X]
        mhat = GradientBoostingRegressor(random_state=0).fit(X[tr], D[tr])  # E[D|X]
        Yres[te] = Y[te] - ell.predict(X[te])
        Dres[te] = D[te] - mhat.predict(X[te])
    return float(np.dot(Dres, Yres) / np.dot(Dres, Dres))


def dml_plm_se(data, n_folds=5):
    """dml_plm plus the Neyman-orthogonal standard error, for a single draw."""
    Y, D, X = data["Y"], data["D"], data["X"]
    n = len(Y)
    Yres = np.zeros(n)
    Dres = np.zeros(n)
    for tr, te in KFold(n_folds, shuffle=True, random_state=1).split(X):
        ell = GradientBoostingRegressor(random_state=0).fit(X[tr], Y[tr])
        mhat = GradientBoostingRegressor(random_state=0).fit(X[tr], D[tr])
        Yres[te] = Y[te] - ell.predict(X[te])
        Dres[te] = D[te] - mhat.predict(X[te])
    theta = float(np.dot(Dres, Yres) / np.dot(Dres, Dres))
    psi = (Yres - theta * Dres) * Dres
    J = np.mean(Dres ** 2)
    se = float(np.sqrt(np.mean(psi ** 2) / J ** 2 / n))
    return theta, se
