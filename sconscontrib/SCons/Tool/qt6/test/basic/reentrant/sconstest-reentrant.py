#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test creation from a cloned environment that already has QT variables.
This makes sure the tool initialization is re-entrant.
"""

import TestSCons

test = TestSCons.TestSCons()

test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

test.pass_test()
