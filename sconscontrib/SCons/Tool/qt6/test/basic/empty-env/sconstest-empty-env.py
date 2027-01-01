#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test Qt creation from a cloned empty environment.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run()

test.run(
    program=test.workpath('main' + TestSCons._exe),
    stderr=None,
    stdout='qt/include/foo6.h\n',
)

test.pass_test()
