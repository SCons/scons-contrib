#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Test Qt with a cloned construction environment.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture("image")
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')
test.run()

cpp_MyFile = [x for x in test.stdout().split('\n') if x.find('MyFile.cpp') != -1]

for x in cpp_MyFile:
    print("x=", x)
    if (x.find('MYLIB_IMPL') < 0) or (x.find('FOOBAZ') < 0):
        print("Did not find MYLIB_IMPL and FOOBAZ on MyFile.cpp compilation line:")
        print(test.stdout())
        test.fail_test()

test.pass_test()
