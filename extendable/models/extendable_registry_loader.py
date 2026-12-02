# Copyright 2022 ACSONE SA/NV
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""

Extendale classes Loader
========================

Load the extendable classes at the build of a registry.

"""
from typing import List, Optional

import odoo
from odoo import api, models

from extendable import main
from extendable.registry import ExtendableClassesRegistry

from ..registry import _extendable_registries_database

# Registries built in this process, by the addons that define extendable
# classes, in loading order: the databases with the same ones share a
# registry instead of building one each.
_extendable_registries_by_addons = {}


class ExtendableRegistryLoader(models.AbstractModel):
    _name = "extendable.registry.loader"
    _description = "Extendable Registry Loader"

    def _register_hook(self):
        # This method is called by Odoo when the registry is built,
        # so in case the registry is rebuilt (an addon installed or
        # updated, cache invalidation...), we look up again the
        # extendable classes of the addons installed now.
        _extendable_registries_database[
            self.env.cr.dbname
        ] = self._get_shared_registry()

    @api.model
    def _get_shared_registry(self):
        """Return the registry of the extendable classes of the installed addons.

        Building a registry for every database of a server costs time and
        memory, so the databases with the same addons share one. Several
        registries can live in the same process: each one has its own classes
        (see ``patch.py``).
        """
        module_matchings = self._get_module_matchings()
        key = self._get_registry_key(module_matchings)
        registry = _extendable_registries_by_addons.get(key)
        if registry is None:
            registry = ExtendableClassesRegistry()
            registry.init_registry(module_matchings)
            _extendable_registries_by_addons[key] = registry
        return registry

    @api.model
    def _get_registry_key(self, module_matchings):
        """The module matchings of the addons that define extendable classes.

        The other addons do not change the registry. The order is kept: it
        gives the order of the extensions.
        """
        addons = {
            module.split(".")[2]
            for module in main._extendable_class_defs_by_module
            if module.startswith("odoo.addons.")
        }
        return tuple(
            matching
            for matching in module_matchings
            if matching.split(".")[2] in addons
        )

    @api.model
    def _init_global_registry(self):
        registry = ExtendableClassesRegistry()
        _extendable_registries_database[self.env.cr.dbname] = registry
        return registry

    @api.model
    def build_registry(
        self,
        registry: ExtendableClassesRegistry,
        states: Optional[List[str]] = None,
        exclude_addons: Optional[List[str]] = None,
    ):
        registry.init_registry(self._get_module_matchings(states, exclude_addons))

    @api.model
    def _get_module_matchings(
        self,
        states: Optional[List[str]] = None,
        exclude_addons: Optional[List[str]] = None,
    ):
        if not states:
            states = ("installed", "to upgrade")
        # lookup all the installed (or about to be) addons and generate
        # the graph, so we can load the components following the order
        # of the addons' dependencies
        graph = odoo.modules.graph.Graph()
        graph.add_module(self.env.cr, "base")

        query = "SELECT name " "FROM ir_module_module " "WHERE state IN %s "
        params = [tuple(states)]
        if exclude_addons:
            query += " AND name NOT IN %s "
            params.append(tuple(exclude_addons))
        self.env.cr.execute(query, params)

        module_list = [name for (name,) in self.env.cr.fetchall() if name not in graph]
        graph.add_modules(self.env.cr, module_list)
        return [f"odoo.addons.{m.name}.*" for m in graph]
