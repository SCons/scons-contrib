#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Check that the correct prefixes/suffixes are appended to the target of
the Qrc() builder. Else, we could not add .qrc and CXX files with the
same prefix to the Program/Library builders.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture("image")
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py','site_scons/site_tools/qt6/__init__.py')
test.run()

test.pass_test()
