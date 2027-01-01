#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Explicitly sets the path list to scan for moc'able files.
The correct CPPPATH is used too, but gets only searched for
normal implicit header dependencies (as is proved by the
the accompanying test that fails).
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('SConscript', 'SConscript')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

test.pass_test()
