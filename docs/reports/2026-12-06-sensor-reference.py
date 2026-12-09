"""Fixed synthetic sensor benchmark. Run with Python 3; no dependencies."""
from random import Random
from time import perf_counter_ns
from statistics import median


def cases(seed, count):
    rng = Random(seed)
    for _ in range(count):
        previous = rng.uniform(-0.15, 0.15)
        current = rng.uniform(-0.15, 0.15)
        magnitude = rng.choice((0.0, 0.0, 0.8, 1.2))
        observed = current + 0.35 * magnitude + 0.8 * previous + rng.gauss(0, 0.025)
        yield previous, current, magnitude, observed


def score(rows, lag, gain):
    errors, elapsed = [], []
    fp = tn = tp = fn = 0
    for previous, current, magnitude, observed in rows:
        t = perf_counter_ns()
        estimate = current + gain * magnitude + lag * previous
        elapsed.append(perf_counter_ns() - t)
        errors.append((estimate - observed) ** 2)
        positive = estimate >= 0.30
        actual = observed >= 0.30
        fp += positive and not actual
        tn += not positive and not actual
        tp += positive and actual
        fn += not positive and actual
    return (sum(errors) / len(errors)) ** 0.5, tp, tn, fp, fn, median(elapsed)


if __name__ == "__main__":
    train = list(cases(1205, 200))
    test = list(cases(1206, 400))
    def mse_for_lag(value):
        return sum((c + 0.35*m + value*p - y)**2 for p,c,m,y in train)
    fitted = min((i/20 for i in range(-20,21)), key=mse_for_lag)
    print("lag fitted on training:", fitted)
    print("method RMSE TP TN FP FN prediction_median_ns")
    for name, lag, gain in [("local",0,0), ("weighted",0,0.35), ("weighted_lag",fitted,0.35)]:
        print(name, *score(test,lag,gain))
