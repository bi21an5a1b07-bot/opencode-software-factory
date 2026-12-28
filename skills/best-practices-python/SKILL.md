---
name: best-practices-python
description: "Idiomatic Python best practices, design patterns, and anti-patterns. Use when you write, verify, or review Python code."
---

# Best practices and design patterns: Python

## Idiomatic best practices
- Catch specific exception types. Keep each `try` body to the smallest code that can raise.
- Derive application errors from `Exception` and end their names with `Error`.
- Compare with `None` by `is` or `is not`, never by `==`.
- Annotate public functions. Write an optional value as `X | None`.
- Use the `type` statement for aliases and PEP 695 syntax for generic functions and classes.
- Use abstract container types such as `collections.abc.Sequence` in parameters.
- Model data with `@dataclass`. Use `frozen=True` for values that must not change.
- Give mutable dataclass fields `field(default_factory=...)`. Never use a mutable default argument.
- Acquire files, sockets, and locks with `with` or `async with`.
- Run related concurrent coroutines in `asyncio.TaskGroup`. Keep a reference to any task from `create_task`.
- Let `CancelledError` propagate through `TaskGroup` and `asyncio.timeout`.
- Mark the public module interface with `__all__`. Prefix internal names with `_`.
- Create a logger per module with `logging.getLogger(__name__)`.
- In tests, patch a name where the code under test looks it up, not where it is defined.
- Do not rely on `assert` for production preconditions; keep them correct when asserts are removed.
- Pass data between threads with `queue.Queue`. Protect shared mutable state with a lock.
- Use `enum.Enum` for a closed set of named constants.

## Appropriate use of design patterns
- Use a function, a lambda, or a `Protocol` with `__call__` instead of a Strategy or Command class.
- Use `typing.Protocol` for structural interfaces. The implementing class needs no base class.
- Use `match` with class, sequence, or mapping patterns, plus `enum.Enum`, instead of Visitor or State classes for a closed set of cases.
- Use `@functools.singledispatch` when dispatch depends on the type of the first argument and the set of types is open.
- Use `@contextmanager` or `@asynccontextmanager` for setup and cleanup pairs.
- Use `@property` only for cheap access without surprises. Keep expensive work in a method.
- Use a `classmethod` as a named constructor. Prefer a module-level function to a `staticmethod`.
- Pass collaborators as function or constructor parameters instead of reading mutable globals.
- Use `abc.ABC` only when the design needs a nominal hierarchy or runtime `isinstance` checks.
- Use `@functools.cache` or `@cached_property` to memoize pure computations.

## Pattern anti-patterns to avoid
- No bare `except:`. Use `except Exception:` only at a boundary that records or re-raises.
- No trivial `get_x` and `set_x` methods for simple attributes. Make the attribute public.
- No abstract base class that forces subclassing when a `Protocol` describes the same operations.
- No mutable module-level state and no global registries.
- No class hierarchy that only groups functions. Use a module.
- No Singleton. Use a module or pass one instance in.
- No Repository or Factory layer over a data store unless the task needs more than one storage backend.
- No `lambda` assigned to a name. Use `def`.
- No fire-and-forget `asyncio.create_task` without a stored reference.
- No premature generics or metaclasses. Add a type parameter only when two or more types use the same code.
- No deep inheritance. Prefer composition and small functions.
