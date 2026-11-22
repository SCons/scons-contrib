#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test that CPPPATH works with generated files.

In the SConscript we really add the necessary path, such that
the compile run is successful. See also the accompanying test
that is supposed to fail.
"""

import os.path

import TestSCons

test = TestSCons.TestSCons()

test.dir_fixture('image')
test.file_fixture('SConscript-after', 'SConscript')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run(stderr=None)

test.pass_test()
