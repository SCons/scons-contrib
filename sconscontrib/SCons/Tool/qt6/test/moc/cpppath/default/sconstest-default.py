#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Default settings for the CPPPATH support of the Automoc feature:
it is enabled and uses the CPPPATH list of the current environment.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('SConscript', 'SConscript')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

test.pass_test()
