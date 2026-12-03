# Compute the 22nd digit of pi (after the decimal point).
from decimal import Decimal, getcontext


def compute_pi(digits: int) -> Decimal:
    """Chudnovsky algorithm for pi with `digits` decimal places."""
    getcontext().prec = digits + 10
    C = 426880 * Decimal(10005).sqrt()
    M = 1
    L = 13591409
    X = 1
    K = 6
    S = L
    for i in range(1, digits // 14 + 2):
        M = (K ** 3 - 16 * K) * M // i ** 3
        L += 545140134
        X *= -262537412640768000
        S += Decimal(M * L) / X
        K += 12
    return C / S


pi = compute_pi(50)
s = str(pi)  # "3.14159265358979..."
dot = s.index(".")
digit22 = s[dot + 22]

print("pi =", s[:32], "...")
print("22nd digit of pi (after decimal) =", digit22)
