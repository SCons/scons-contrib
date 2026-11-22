#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
A simple test for VariantDir, in connection with basic
automocing from cxx and header files and the Uic6 builder.
"""

import sys

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run(arguments="bld/test_realqt" + TestSCons._exe)

test.pass_test()
