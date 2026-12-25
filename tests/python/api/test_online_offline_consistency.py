"""An online result at step i must equal the offline result at step i - h.

h is the horizon of the formula, that is, how far it looks into the future.
The expected values are computed by hand from the definition of STL.
"""
import pytest
import rtamt


def parse(spec_type, formula):
    spec = spec_type()
    spec.declare_var('a', 'float')
    spec.set_sampling_period(1, 's', 0.1)
    spec.spec = formula
    spec.parse()
    return spec


def run_offline(formula, signal):
    spec = parse(rtamt.StlDiscreteTimeOfflineSpecification, formula)
    result = spec.evaluate({'time': list(range(len(signal))), 'a': list(signal)})
    return [value for _, value in result]


def run_online(formula, signal):
    spec = parse(rtamt.StlDiscreteTimeOnlineSpecification, formula)
    spec.pastify()
    return [spec.update(i, [('a', value)]) for i, value in enumerate(signal)]


def check(formula, horizon, signal, expected):
    assert run_offline(formula, signal)[:len(signal) - horizon] == expected
    assert run_online(formula, signal)[horizon:] == expected


@pytest.mark.parametrize('formula, horizon, signal, expected', [
    # a + 5
    ('a >= -5', 0, [1, -3, -9], [6, 2, -4]),
    # -a - 2
    ('-a >= 2', 0, [1, -3, -9], [-3, 1, 7]),
    # max(a[t], a[t+1]) + 5
    ('eventually[0,1](a >= -5)', 1, [1, -3, -9, 0], [6, 2, 5]),
    # min(a[t] + 5, max(a[t], a[t+1]) + 100), the first operand must be delayed
    ('(a >= -5) and (eventually[0,1](a >= -100))', 1, [1, -3, -9, 0], [6, 2, -4]),
    # -max(a[t], a[t+1]) + 1
    ('-(eventually[0,1] a) >= -1', 1, [1, -3, -9, 0], [0, 4, 1]),
])
def test_pastify_keeps_minus_sign(formula, horizon, signal, expected):
    check(formula, horizon, signal, expected)
