#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Ensures that no rebuilds get triggered when the order of the source
list changes in the Automoc routine(s).
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

test.run()
test.up_to_date(options="-n", arguments=".")
test.up_to_date(options="-n reverted=1", arguments=".")
test.pass_test()
