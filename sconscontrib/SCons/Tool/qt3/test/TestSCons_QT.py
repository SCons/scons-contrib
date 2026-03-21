# MIT License
#
# Copyright The SCons Foundation
#
# Permission is hereby granted, free of charge, to any person obtaining
# a copy of this software and associated documentation files (the
# "Software"), to deal in the Software without restriction, including
# without limitation the rights to use, copy, modify, merge, publish,
# distribute, sublicense, and/or sell copies of the Software, and to
# permit persons to whom the Software is furnished to do so, subject to
# the following conditions:
#
# The above copyright notice and this permission notice shall be included
# in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
# KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
# WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
# LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
# WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

"""
TestSCons subclass for Qt3 testing.

This module provides a TestSCons subclass specifically for testing Qt3
functionality. It includes methods for setting up dummy Qt installations
and creating appropriate SConstruct files for Qt3 tests.

This is not a testcase - it is the extension to the existing SCons
test framework (where it used to live) that you need to run the actual
test cases.
"""

from __future__ import annotations

from TestSCons import TestSCons, noisy_ar
from TestCmd import _python_


class TestSConsQt(TestSCons):
    """TestSCons subclass for Qt3 testing.

    This class extends TestSCons with methods specific to Qt3 tool testing,
    including setting up a dummy Qt installation and creating appropriate
    SConstruct files for Qt3 projects.
    """

    def Qt_dummy_installation(self, dir: str = 'qt') -> None:
        """Create a dummy Qt installation for testing.

        Sets up a minimal Qt directory structure with mock moc and uic tools
        that can be used for testing the Qt3 builder.

        Args:
            dir: Directory name for the dummy Qt installation (default: 'qt')
        """
        # create a dummy qt installation

        self.subdir(dir, [dir, 'bin'], [dir, 'include'], [dir, 'lib'])

        self.write(
            [dir, 'bin', 'mymoc.py'],
            """\
import getopt
import sys
import re

# -w and -z are fake options used in test/QT/QTFLAGS.py
cmd_opts, args = getopt.getopt(sys.argv[1:], 'io:wz', [])
impl = 0
opt_string = ''
for opt, arg in cmd_opts:
    if opt == '-o':
        outfile = arg
    elif opt == '-i':
        impl = 1
    else:
        opt_string = opt_string + ' ' + opt

with open(outfile, 'w') as ofp:
    ofp.write("/* mymoc.py%s */\\n" % opt_string)
    for a in args:
        with open(a, 'r') as ifp:
            contents = ifp.read()
        a = a.replace('\\\\', '\\\\\\\\')
        subst = r'{ my_qt_symbol( "' + a + '\\\\n" ); }'
        if impl:
            contents = re.sub(r'#include.*', '', contents)
        ofp.write(contents.replace('Q_OBJECT', subst))
sys.exit(0)
""",
        )

        self.write(
            [dir, 'bin', 'myuic.py'],
            """\
import os.path
import re
import sys

output_arg = 0
impl_arg = 0
impl = None
source = None
opt_string = ''
for arg in sys.argv[1:]:
    if output_arg:
        outfile = arg
        output_arg = 0
    elif impl_arg:
        impl = arg
        impl_arg = 0
    elif arg == "-o":
        output_arg = 1
    elif arg == "-impl":
        impl_arg = 1
    elif arg[0:1] == "-":
        opt_string = opt_string + ' ' + arg
    else:
        if source:
            sys.exit(1)
        source = sourceFile = arg

with open(outfile, 'w') as ofp, open(source, 'r') as ifp:
    ofp.write("/* myuic.py%s */\\n" % opt_string)
    if impl:
        ofp.write('#include "' + impl + '"\\n')
        includes = re.findall('<include.*?>(.*?)</include>', ifp.read())
        for incFile in includes:
            # this is valid for ui.h files, at least
            if os.path.exists(incFile):
                ofp.write('#include "' + incFile + '"\\n')
    else:
        ofp.write('#include "my_qobject.h"\\n' + ifp.read() + " Q_OBJECT \\n")
sys.exit(0)
""",
        )

        self.write(
            [dir, 'include', 'my_qobject.h'],
            """\
#define Q_OBJECT ;
void my_qt_symbol(const char *arg);
""",
        )

        self.write(
            [dir, 'lib', 'my_qobject.cpp'],
            """\
#include "../include/my_qobject.h"
#include <stdio.h>
void my_qt_symbol(const char *arg) {
  fputs(arg, stdout);
}
""",
        )

        self.write(
            [dir, 'lib', 'SConstruct'],
            r"""
import sys
DefaultEnvironment(tools=[])  # test speedup
env = Environment()
if sys.platform == 'win32':
    env.StaticLibrary('myqt', 'my_qobject.cpp')
else:
    env.SharedLibrary('myqt', 'my_qobject.cpp')
""",
        )

        self.run(
            chdir=self.workpath(dir, 'lib'),
            arguments='.',
            stderr=noisy_ar,
            match=self.match_re_dotall,
        )

        self.QT = self.workpath(dir)
        self.QT_LIB = 'myqt'
        self.QT_MOC = f"{_python_} {self.workpath(dir, 'bin', 'mymoc.py')}"
        self.QT_UIC = f"{_python_} {self.workpath(dir, 'bin', 'myuic.py')}"
        self.QT_LIB_DIR = self.workpath(dir, 'lib')

    def Qt_create_SConstruct(self, place, qt_tool: str = 'qt3') -> None:
        """Create a SConstruct file for Qt3 testing.

        Generates a SConstruct file configured for Qt3 building, with
        optional variant directory support.

        Args:
            place: File path or list of path components for the SConstruct file
            qt_tool: Qt tool name to use (default: 'qt3')
        """
        if isinstance(place, list):
            place = self.workpath(*place)

        var_prefix = qt_tool.upper()
        self.write(
            place,
            f"""\
if ARGUMENTS.get('noqtdir', 0):
    {var_prefix}DIR = None
else:
    {var_prefix}DIR = r'{self.QT}'
DefaultEnvironment(tools=[])  # test speedup
env = Environment(
    {var_prefix}DIR={var_prefix}DIR,
    {var_prefix}_LIB=r'{self.QT_LIB}',
    {var_prefix}_MOC=r'{self.QT_MOC}',
    {var_prefix}_UIC=r'{self.QT_UIC}',
    tools=['default', '{qt_tool}'],
)
dup = 1
if ARGUMENTS.get('variant_dir', 0):
    if ARGUMENTS.get('chdir', 0):
        SConscriptChdir(1)
    else:
        SConscriptChdir(0)
    dup = int(ARGUMENTS.get('dup', 1))
    if dup == 0:
        builddir = 'build_dup0'
        env['QT_DEBUG'] = 1
    else:
        builddir = 'build'
    VariantDir(builddir, '.', duplicate=dup)
    print(builddir, dup)
    sconscript = Dir(builddir).File('SConscript')
else:
    sconscript = File('SConscript')
Export("env dup")
SConscript(sconscript)
""",
        )
