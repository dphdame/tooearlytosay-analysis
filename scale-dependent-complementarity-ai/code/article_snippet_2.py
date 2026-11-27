import numpy as np
from scipy.special import roots_legendre, roots_hermite, ndtri, softmax

Gamma0, kappa, rho, sigma_theta, alpha = -2.20, 1.10, .50, 2.5, .222  # planted truth
DA = np.array([-4.65, -4.35, -4.50, -4.10, -4.30, -3.95])
DB = np.array([-4.45, -4.70, -4.20, -4.40, -4.00, -4.25])
price_B = np.array([20, 22, 18, 21, 17, 20])
x, wx = roots_legendre(80)
y, wy = roots_hermite(64)
z, wz = roots_hermite(24)
y, wy, z, wz = y*np.sqrt(2), wy/np.sqrt(np.pi), z*np.sqrt(2), wz/np.sqrt(np.pi)
for sigma_u, target in [(0., (.0136, -.3157)), (1., (.0129, -.2928))]:
    recovered = []
    # Integrate over the bottom half, then the top decile, of average taste.
    for lo, hi in [(-10., 0.), (ndtri(.9), 10.)]:
        q = (lo+hi)/2 + (hi-lo)*x/2
        wq = (hi-lo)*wx/2*np.exp(-q*q/2)/np.sqrt(2*np.pi)
        q, t, u = np.meshgrid(q, y, z, indexing='ij')
        weights = wq[:, None, None]*wy[None, :, None]*wz[None, None, :]
        bar = sigma_theta*np.sqrt((1+rho)/2)*q
        spread = sigma_theta*np.sqrt((1-rho)/2)*t
        A, B = DA + (bar+spread)[..., None], DB + (bar-spread)[..., None]
        # The planted interaction rises with average taste through kappa.
        both = A+B+Gamma0+kappa*bar[..., None]+sigma_u*u[..., None]
        p = softmax(np.stack([np.zeros_like(A), A, B, both], axis=-1), axis=-1)
        sA, sB = p[..., 1]+p[..., 3], p[..., 2]+p[..., 3]
        derivative = (-alpha*price_B*(p[..., 3]-sA*sB)).mean(axis=-1)
        recovered.append(np.sum(weights*derivative) / np.sum(weights*sA.mean(axis=-1)))
    print(f'sigma_u={sigma_u:.0f}: low half {recovered[0]:+.4f}, '
          f'top decile {recovered[1]:+.4f}')
    assert recovered[0] > 0 > recovered[1]
    assert np.allclose(recovered, target, atol=.00005)
