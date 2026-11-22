#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
A simple test, ensuring that the Q_OBJECT keyword in a
literal C/C++ string does not trigger automocing.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../../qtenv.py')
test.file_fixture('../../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()

test.pass_test()
