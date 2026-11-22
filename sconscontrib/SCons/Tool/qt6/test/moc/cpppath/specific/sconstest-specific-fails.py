#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Explicitly sets the path list to scan for mocable files, but to a wrong folder.
Although the correct CPPPATH is used, this lets the test fail...
and proves that the option QT6_AUTOMOC_CPPPATH really has an effect.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('SConscript-fails','SConscript')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py','site_scons/site_tools/qt6/__init__.py')

test.run(status=2, stderr=None)

test.pass_test()
