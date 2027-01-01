#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
A simple test for a few C/C++ comments, containing the
string Q_OBJECT. With the QT6_GOBBLECOMMENTS variable set,
no automocing should get triggered.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

test.pass_test()
