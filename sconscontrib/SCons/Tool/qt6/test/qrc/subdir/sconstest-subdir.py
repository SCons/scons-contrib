#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
In this test the QRC file is placed in a subfolder (qrc/icons.qrc). The
Qrc6() builder should correctly strip the leading path and set the "-name"
option for the RCC executable to "icons" only.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture("image")
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py','site_scons/site_tools/qt6/__init__.py')
test.run()

test.pass_test()
