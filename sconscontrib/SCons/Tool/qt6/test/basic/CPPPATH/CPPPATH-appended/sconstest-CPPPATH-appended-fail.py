#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test that an appended relative CPPPATH works with generated files.

This is basically the same as CPPPATH.py, but the include path
is env.Append-ed and everything goes into sub directory "sub".
The SConscript does not add the necessary path, such that
the compile run actually fails. Together with the second
test, this demonstrates that the CPPPATH has an effect.

"""

import os.path

import TestSCons

test = TestSCons.TestSCons()

test.dir_fixture('image')
test.file_fixture('SConscript-before', 'sub/SConscript')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run(status=2, stderr=None)

test.pass_test()
