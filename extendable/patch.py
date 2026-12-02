# Copyright 2026 Commitsun
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)
"""Let several extendable registries live in the same process.

The body of a class runs once, so all its methods that call ``super()``
without arguments share one ``__class__`` cell, and ``type.__new__`` points
that cell to the class it creates. A registry builds its classes from the
namespaces of the original class definitions, so the cell ends up pointing to
the classes of the last registry built, and ``super()`` fails in the classes
of every other registry: "super(type, obj): obj must be an instance or
subtype of type" (OCA/rest-framework#586). On a server with several
databases, each one has its own registry.

Every clone of a class definition, which one registry build uses, gets its
own namespace and its own ``__class__`` cell.
"""

import dataclasses
import functools
import types

from extendable import main


def _with_class_cell(value, cell):
    """Return ``value`` with ``cell`` as its ``__class__`` cell.

    A copy is returned only when ``value`` uses the cell.
    """
    if isinstance(value, types.FunctionType):
        code = value.__code__
        if "__class__" not in code.co_freevars:
            return value
        closure = list(value.__closure__)
        closure[code.co_freevars.index("__class__")] = cell
        new = types.FunctionType(
            code,
            value.__globals__,
            value.__name__,
            value.__defaults__,
            tuple(closure),
        )
        new.__kwdefaults__ = value.__kwdefaults__
        new.__qualname__ = value.__qualname__
        new.__doc__ = value.__doc__
        new.__module__ = value.__module__
        new.__annotations__ = dict(value.__annotations__)
        new.__dict__.update(value.__dict__)
        return new
    if isinstance(value, (classmethod, staticmethod)):
        func = _with_class_cell(value.__func__, cell)
        return value if func is value.__func__ else type(value)(func)
    if isinstance(value, property):
        funcs = (value.fget, value.fset, value.fdel)
        new_funcs = [func and _with_class_cell(func, cell) for func in funcs]
        if all(new is old for new, old in zip(new_funcs, funcs)):
            return value
        return type(value)(*new_funcs, value.__doc__)
    if isinstance(value, functools.cached_property):
        func = _with_class_cell(value.func, cell)
        return value if func is value.func else type(value)(func)
    # Decorators that keep the function in a dataclass, like the pydantic ones
    # (field_validator, model_validator, computed_field...)
    if (
        dataclasses.is_dataclass(value)
        and not isinstance(value, type)
        and hasattr(value, "wrapped")
    ):
        wrapped = _with_class_cell(value.wrapped, cell)
        if wrapped is value.wrapped:
            return value
        return dataclasses.replace(value, wrapped=wrapped)
    return value


_original_clone = main.ExtendableClassDef.clone


def _clone(self):
    clone = _original_clone(self)
    namespace = dict(self.namespace)
    if "__classcell__" in namespace:
        cell = types.CellType()
        namespace = {
            key: _with_class_cell(value, cell) for key, value in namespace.items()
        }
        namespace["__classcell__"] = cell
    clone.namespace = namespace
    return clone


def patch_class_def_clone():
    if main.ExtendableClassDef.clone is not _clone:
        main.ExtendableClassDef.clone = _clone
