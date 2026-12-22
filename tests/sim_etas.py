"""Simulator ETAS sederhana (proses percabangan) untuk menguji estimasi parameter."""
import numpy as np


def simulasi(th, mc=4.5, b=1.0, hari=3650.0, kotak=((-10, 5), (95, 140)), seed=0, t_maks=365.0):
    rng = np.random.default_rng(seed)
    mu, A, alpha, c, p, D, q, gamma = th
    beta = b * np.log(10)
    n0 = rng.poisson(mu * hari)
    gen = [(rng.uniform(0, hari), rng.uniform(*kotak[0]), rng.uniform(*kotak[1]), mc + rng.exponential(1 / beta), -1)
           for _ in range(n0)]
    semua = list(gen)
    while gen:
        baru = []
        for (t, la, lo, m, _) in gen:
            k = rng.poisson(A * np.exp(alpha * (m - mc)))
            for _ in range(k):
                u = rng.uniform()
                dt = c * ((1 - u * (1 - (1 + t_maks / c) ** (1 - p))) ** (1 / (1 - p)) - 1)  # dipotong di t_maks
                if t + dt > hari:
                    continue
                sig = D ** 2 * np.exp(gamma * (m - mc))
                r = np.sqrt(sig * ((1 - rng.uniform()) ** (1 / (1 - q)) - 1))
                a = rng.uniform(0, 2 * np.pi)
                baru.append((t + dt, la + r * np.sin(a) / 111.195,
                             lo + r * np.cos(a) / (111.195 * np.cos(np.radians(la))), mc + rng.exponential(1 / beta), 1))
        semua += baru
        gen = baru
    semua.sort()
    return [{"id": f"s{k}", "t": t * 86400, "lat": la, "lon": lo, "mag": m, "latar": asal < 0}
            for k, (t, la, lo, m, asal) in enumerate(semua)]
