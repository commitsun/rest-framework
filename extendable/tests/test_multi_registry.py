# Copyright 2026 Commitsun
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

from odoo.tests.common import TransactionCase

from extendable import context
from extendable.main import ExtendableMeta
from extendable.registry import ExtendableClassesRegistry

from ..models.extendable_registry_loader import _extendable_registries_by_addons
from .common import ExtendableMixin

# Two python modules, so that a registry can load the base class without its
# extension, like a database where the extending addon is not installed
BASE_MODULE = "odoo.addons.extendable.tests.multi_registry_base"
EXTENSION_MODULE = "odoo.addons.extendable.tests.multi_registry_extension"


class TestMultiRegistry(TransactionCase, ExtendableMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backup_extendable_registry()
        cls.addClassCleanup(cls.restore_extendable_registry)

        class Greeting(metaclass=ExtendableMeta):
            __module__ = BASE_MODULE

            @classmethod
            def words(cls):
                return ["hello"]

        class GreetingExtension(Greeting, extends=True):
            __module__ = EXTENSION_MODULE

            @classmethod
            def words(cls):
                return super().words() + ["world"]

        cls.Greeting = Greeting

    def _build_registry(self, *modules):
        registry = ExtendableClassesRegistry()
        registry.init_registry(list(modules))
        return registry

    def _words(self, registry):
        token = context.extendable_registry.set(registry)
        try:
            return self.Greeting.words()
        finally:
            context.extendable_registry.reset(token)

    def test_super_with_several_registries(self):
        # One registry per database: building one must not break super() in
        # the ones built before
        first = self._build_registry(BASE_MODULE, EXTENSION_MODULE)
        second = self._build_registry(BASE_MODULE, EXTENSION_MODULE)
        without_extension = self._build_registry(BASE_MODULE)
        self.assertEqual(self._words(first), ["hello", "world"])
        self.assertEqual(self._words(second), ["hello", "world"])
        self.assertEqual(self._words(without_extension), ["hello"])

    def test_registry_key(self):
        loader = self.env["extendable.registry.loader"]
        self.assertEqual(loader._get_registry_key(["odoo.addons.base.*"]), ())
        self.assertEqual(
            loader._get_registry_key(
                ["odoo.addons.base.*", "odoo.addons.extendable.*"]
            ),
            ("odoo.addons.extendable.*",),
        )

    def test_shared_registry(self):
        saved = dict(_extendable_registries_by_addons)

        def restore():
            _extendable_registries_by_addons.clear()
            _extendable_registries_by_addons.update(saved)

        self.addCleanup(restore)
        loader = self.env["extendable.registry.loader"]
        registry = loader._get_shared_registry()
        self.assertTrue(registry.ready)
        self.assertIs(loader._get_shared_registry(), registry)
