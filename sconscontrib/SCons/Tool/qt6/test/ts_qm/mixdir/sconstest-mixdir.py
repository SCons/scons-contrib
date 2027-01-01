#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Runs the Ts() builder with a mix of files and dirs as
input (list of sources).
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture("image")
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run(stderr=None)

test.must_exist(test.workpath('my_en.ts'))
test.must_contain(test.workpath('my_en.ts'), 'SCons rocks!')
test.must_contain(test.workpath('my_en.ts'), 'And Qt5 too!')

test.pass_test()
