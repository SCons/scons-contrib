#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Tests that the Ts() and Qm() builders accept and
process multiple targets correctly.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture("image")
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run(stderr=None)

test.must_exist(test.workpath('my_en.ts'))
test.must_exist(test.workpath('my_de.ts'))
test.must_contain(test.workpath('my_en.ts'), 'SCons rocks!')
test.must_contain(test.workpath('my_de.ts'), 'SCons rocks!')
test.must_exist(test.workpath('my_en.qm'))
test.must_exist(test.workpath('my_de.qm'))

test.run(options='-c')

test.must_exist(test.workpath('my_en.ts'))
test.must_exist(test.workpath('my_de.ts'))
test.must_not_exist(test.workpath('my_en.qm'))
test.must_not_exist(test.workpath('my_de.qm'))

test.pass_test()
