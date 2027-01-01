#!/usr/bin/env python
#
# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""
Create a moc file from a cpp file.
"""

import TestSCons

test = TestSCons.TestSCons()
test.dir_fixture('image')
test.file_fixture('../../qtenv.py')
test.file_fixture('../../../__init__.py', 'site_scons/site_tools/qt6/__init__.py')

lib_aaa = 'aaa_lib'  # Alias for the Library
moc = 'aaa.moc'

test.run(arguments=lib_aaa, stderr=TestSCons.noisy_ar, match=TestSCons.match_re_dotall)
test.up_to_date(options='-n', arguments=lib_aaa)

test.write('aaa.cpp', r"""
#include "aaa.h"

#include <QObject>

class aaa : public QObject
{
  Q_OBJECT

public:
  aaa() {};
};

#include "%s"

// Using the class
void dummy_a()
{
  aaa a;
}
"""
    % moc,
)

test.not_up_to_date(options='-n', arguments=moc)
test.run(options='-c', arguments=lib_aaa)
test.run(
    arguments="variant_dir=1 " + lib_aaa,
    stderr=TestSCons.noisy_ar,
    match=TestSCons.match_re_dotall,
)
test.run(arguments="variant_dir=1 chdir=1 " + lib_aaa)
test.must_exist(test.workpath('build', moc))
test.run(
    arguments="variant_dir=1 dup=0 " + lib_aaa,
    stderr=TestSCons.noisy_ar,
    match=TestSCons.match_re_dotall,
)
test.must_exist(test.workpath('build_dup0', moc))

test.pass_test()
