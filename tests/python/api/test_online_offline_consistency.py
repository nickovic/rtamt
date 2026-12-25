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


@pytest.mark.parametrize('formula, horizon, signal, expected', [
    # max(a[t-2], ..., a[t])
    ('(once[0,2](a >= 0)) and (once[0,2](a >= 0))', 0,
     [1, -1, -1, -1, -1], [1, 1, 1, -1, -1]),
    # min(a[t-2], ..., a[t])
    ('(historically[0,2](a >= 0)) or (historically[0,2](a >= 0))', 0,
     [-1, 1, 1, 1, 1], [-1, -1, -1, 1, 1]),
    # max(a[t], a[t+1], a[t+2])
    ('(eventually[0,2](a >= 0)) and (eventually[0,2](a >= 0))', 2,
     [1, -1, -1, -1, -1], [1, -1, -1]),
    # a[t-1], and inf at t = 0
    ('(prev (a >= 0)) and (prev (a >= 0))', 0,
     [1, -2, 3, -4], [float('inf'), 1, -2, 3]),
    # min(-a[t-1], a[t]), where a[-1] = -inf
    ('(rise(a >= 0)) and (rise(a >= 0))', 0,
     [1, -2, 3, -4], [1, -2, 2, -4]),
    # a[t] >= 1 holds at t = 0 only, a[t] >= -1 always holds
    # t = 0: 0, t = 1: min(0, 0), t = 2: min(0, 0, 0), t = 3: the witness at t = 0 is too old
    ('((a >= -1) since[0,2] (a >= 1)) and ((a >= -1) since[0,2] (a >= 1))', 0,
     [1, -1, -1, -1], [0, 0, 0, -2]),
    # the repeated subformula is itself nested in a repeated subformula
    ('(once[0,1](once[0,1](a >= 0))) and (once[0,1](once[0,1](a >= 0)))', 0,
     [1, -1, -1, -1, -1], [1, 1, 1, -1, -1]),
])
def test_repeated_subformula_is_updated_once(formula, horizon, signal, expected):
    check(formula, horizon, signal, expected)


def test_subformula_repeated_in_sub_spec_is_updated_once():
    spec = rtamt.StlDiscreteTimeOnlineSpecification()
    spec.declare_var('a', 'float')
    spec.declare_var('recent', 'float')
    spec.add_sub_spec('recent = once[0,2](a >= 0);')
    spec.spec = 'recent and (once[0,2](a >= 0))'
    spec.parse()
    spec.pastify()
    result = [spec.update(i, [('a', value)]) for i, value in enumerate([1, -1, -1, -1, -1])]
    assert result == [1, 1, 1, -1, -1]


def test_values_of_repeated_subformulas_are_available():
    spec = parse(rtamt.StlDiscreteTimeOnlineSpecification,
                 '(once[0,2](a >= 0)) and (once[0,2](a >= 0))')
    left, right = spec.ast.specs[0].children
    for i, (value, expected) in enumerate(zip([1, -1, -1, -2], [1, 1, 1, -1])):
        spec.update(i, [('a', value)])
        assert spec.ast.results[left] == expected
        assert spec.ast.results[right] == expected
        # every node keeps its own up-to-date result, down to the predicates
        assert spec.ast.results[left.children[0]] == value
        assert spec.ast.results[right.children[0]] == value


@pytest.mark.parametrize('formula, horizon, signal, expected', [
    # min(a[t-2], ..., a[t]), the second operand is at least 99
    ('(historically[0,2](a >= 0)) and (eventually[0,1](a >= 0 - 100))', 1,
     [1, -1, 1, 1, 1, 1], [1, -1, -1, -1, 1]),
    # min(a[t-2], a[t-1]), and inf at t = 0, where the window is empty,
    # so that the second operand max(1, -1, 2) + 100 remains
    ('(historically[1,2](a >= 0)) and (eventually[0,2](a >= 0 - 100))', 2,
     [1, -1, 2, 3, 4, 5], [102, 1, -1, -1]),
    # min(a[t-1], a[t]) delayed below a future operator, then max over t and t + 1
    ('(eventually[0,1](historically[0,1](a >= 0))) and (eventually[0,3](a >= 0 - 100))', 3,
     [1, -1, 1, 2, 3, 4], [1, -1, 1]),
])
def test_delayed_historically_is_kept(formula, horizon, signal, expected):
    check(formula, horizon, signal, expected)


SIGNAL = [1, -2, 5, 3, -4, 2, 0]


@pytest.mark.parametrize('formula, horizon, signal, expected', [
    ('(eventually[0,1000ms](a >= 0)) and (eventually[0,2](a >= 0))', 2,
     [1, 1, 1, 1, 1, 1], [1, 1, 1, 1]),
    # max(a[t], a[t+1])
    ('(eventually[0,1000ms](a >= 0)) and (eventually[0,2](a >= 0))', 2,
     SIGNAL, [1, 5, 5, 3, 2]),
    ('eventually[0,1000ms](a >= 0)', 1, SIGNAL, [1, 5, 5, 3, 2, 2]),
    # min(a[t+1], a[t+2])
    ('always[1000ms,2s](a >= 0)', 2, SIGNAL, [-2, 3, -4, -4, 0]),
    # the bound without unit takes the unit of the other one
    ('always[1000,2000ms](a >= 0)', 2, SIGNAL, [-2, 3, -4, -4, 0]),
    # min(a[t] + 9, a[t+1]), which is a[t+1] for this signal
    ('(a >= 0 - 9) until[1000ms,1s] (a >= 0)', 1, SIGNAL, [-2, 5, 3, -4, 2, 0]),
    # max(a[t-1], a[t])
    ('once[0,1000ms](a >= 0)', 0, SIGNAL, [1, 1, 5, 5, 3, 2, 2]),
    # min(a[t-1], a[t])
    ('historically[0,1000ms](a >= 0)', 0, SIGNAL, [1, -2, -2, 3, -4, -4, 0]),
    # max(a[t], min(a[t] + 9, a[t-1])), that is, max(a[t-1], a[t])
    ('(a >= 0 - 9) since[0,1000ms] (a >= 0)', 0, SIGNAL, [1, 1, 5, 5, 3, 2, 2]),
    # min(max(a[t-1], a[t]), max(a[t], a[t+1]) + 100), the first operand is delayed
    ('(once[0,1000ms](a >= 0)) and (eventually[0,1](a >= 0 - 100))', 1,
     SIGNAL, [1, 1, 5, 5, 3, 2]),
])
def test_bounds_with_units(formula, horizon, signal, expected):
    check(formula, horizon, signal, expected)


def test_bounds_with_default_unit():
    signal = [3, -7, 9, 1, -5, 4, -2, 6, 0, -8]
    formula = '(eventually[0,1s](a >= 0)) and (once[0,500](a >= 0))'
    times = [500 * i for i in range(len(signal))]
    specs = []
    for spec_type in (rtamt.StlDiscreteTimeOfflineSpecification,
                      rtamt.StlDiscreteTimeOnlineSpecification):
        spec = spec_type()
        spec.declare_var('a', 'float')
        spec.ast.unit = 'ms'
        spec.set_sampling_period(500, 'ms', 0.1)
        spec.spec = formula
        spec.parse()
        specs.append(spec)
    offline, online = specs
    online.pastify()

    # min(max(a[t], a[t+1], a[t+2]), max(a[t-1], a[t]))
    expected = [3, 3, 9, 4, 1, 4, 4, 6]
    result = offline.evaluate({'time': times, 'a': list(signal)})
    assert [value for _, value in result][:-2] == expected
    assert [online.update(t, [('a', value)]) for t, value in zip(times, signal)][2:] == expected


# The package rtamt 0.4.10 on PyPI delays the operands of a predicate and the
# predicate itself.
@pytest.mark.parametrize('formula, horizon, signal, expected', [
    # min(a[t+1], a[t])
    ('(always[1,1](a >= 0)) and (always[0,0](a >= 0))', 1,
     [1, -2, 3, 4, 5], [-2, -2, 3, 4]),
    # min(max(a[t], a[t+1], a[t+2]), a[t] - 1)
    ('(eventually[0,2](a >= 0)) and (a >= 1)', 2,
     [1, -2, 3, 4, 5], [0, -3, 2]),
])
def test_predicate_is_delayed_once(formula, horizon, signal, expected):
    check(formula, horizon, signal, expected)
