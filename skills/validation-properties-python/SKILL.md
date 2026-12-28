---
name: validation-properties-python
description: "Python validation property pair syntax using Hypothesis and optional Atheris fuzzing. Use together with validation-properties in Python repositories."
---

# Validation properties: Python (Hypothesis)

- Tags: "# VAL <field> reject" and "# VAL <field> accept"
- Optional coverage-guided fuzzer: Atheris.

```python
from hypothesis import given, strategies as st
def valid_age(): return st.integers(0, 130)
# VAL age reject
@given(a=st.one_of(st.just(-1), st.just(131), st.integers(max_value=-1), st.integers(min_value=131), st.text(), st.none()))
def test_age_rejects_invalid(a):
    assert not is_valid_age(a)
# VAL age accept
@given(a=valid_age())
def test_age_accepts_valid(a):
    assert is_valid_age(a)
```
