#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test the manual QT builder calls.
"""

import TestSCons

test = TestSCons.TestSCons()

test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

# normal invocation
test.must_exist(test.workpath('include', 'moc_aaa.cc'))
test.must_exist(test.workpath('bbb.moc'))
test.must_exist(test.workpath('ui', 'ccc.h'))
test.must_exist(test.workpath('ui', 'moc_ccc.cc'))

# manual target spec.
test.must_exist(test.workpath('moc-ddd.cpp'))
test.must_exist(test.workpath('moc_eee.cpp'))
test.must_exist(test.workpath('include', 'uic_fff.hpp'))
test.must_exist(test.workpath('fff.cpp'))

test.pass_test()
