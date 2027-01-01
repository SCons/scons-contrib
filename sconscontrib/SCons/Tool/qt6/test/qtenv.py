# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

import glob
import os
import shlex
import subprocess
import sys
from pathlib import Path

from SCons import Environment


def findQtBinParentPath(qtpath):
    """Within the given 'qtpath', search for a bin directory
    containing the 'lupdate' executable and return
    its parent path.
    """
    for path, dirs, files in os.walk(qtpath):
        for d in dirs:
            if d == 'bin':
                if sys.platform.startswith("linux"):
                    lpath = os.path.join(path, d, 'lupdate')
                else:
                    lpath = os.path.join(path, d, 'lupdate.exe')
                if os.path.isfile(lpath):
                    return path

    return ""


def findMostRecentQtPath(dpath):
    paths = glob.glob(dpath)
    if len(paths):
        paths.sort()
        return findQtBinParentPath(paths[-1])

    return ""


def detectLatestQtVersion():
    if sys.platform.startswith("linux"):
        # Inspect '/usr/local/Qt' first...
        p = findMostRecentQtPath('/usr/local/Qt-*')
        if not p:
            # ... then inspect '/usr/local/Trolltech'...
            p = findMostRecentQtPath('/usr/local/Trolltech/*')
        if not p:
            # ...then try to find a binary install...
            p = findMostRecentQtPath('/opt/Qt*')
        if not p:
            # ...then try to find a binary SDK.
            p = findMostRecentQtPath('/opt/qtsdk*')

    else:
        # Simple check for Windows: inspect only 'C:\Qt'
        paths = glob.glob(os.path.join('C:\\', 'Qt', 'Qt*'))
        p = ""
        if len(paths):
            paths.sort()
            # Select version with highest release number
            paths = glob.glob(os.path.join(paths[-1], '6*'))
            if len(paths):
                paths.sort()
                # Is it a MinGW or VS installation?
                p = findMostRecentQtPath(os.path.join(paths[-1], 'mingw*'))
                if not p:
                    # No MinGW, so try VS...
                    p = findMostRecentQtPath(os.path.join(paths[-1], 'msvc*'))

    return os.environ.get("QT6DIR", p)


def findUtf8Locale():
    """Return an installed UTF-8 locale, if one can be found.

    Qt's command-line tools complain when the locale is not UTF-8, which
    otherwise makes tests fail on systems running with a plain C locale.
    """
    if os.name != 'posix':
        return None

    candidates = ('C.UTF-8', 'C.utf8', 'en_US.UTF-8', 'en_US.utf8')
    try:
        available = subprocess.check_output(
            ['locale', '-a'],
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
        ).splitlines()
    except (OSError, subprocess.SubprocessError):
        return None

    for candidate in candidates:
        if candidate in available:
            return candidate
    return None


def compilerDefines(env):
    """Return the preprocessor definitions of the configured C++ compiler."""
    compiler = env.get('CXX')
    if not compiler:
        return {}

    try:
        command = shlex.split(env.subst(compiler))
        output = subprocess.check_output(
            [*command, '-dM', '-E', '-x', 'c++', os.devnull],
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}

    defines = {}
    for line in output.splitlines():
        parts = line.split(maxsplit=2)
        if len(parts) == 3 and parts[0] == '#define':
            defines[parts[1]] = parts[2]
    return defines


def testCxxFlags(env):
    """Return C++ flags for building the Qt6 test programs."""
    flags = ['-fPIC', '--std=c++17']

    # GCC 16 warns about constructs in the Qt6 headers themselves. Treat
    # that as environment noise rather than a failure of the tool.
    defines = compilerDefines(env)
    if '__GNUC__' in defines and '__clang__' not in defines:
        try:
            if int(defines['__GNUC__']) >= 16:
                flags.append('-Wno-sfinae-incomplete')
        except ValueError:
            pass

    return flags


def createQtEnvironment(qtdir=None, env=None):
    if not env:
        env = Environment.Environment(tools=['default'])
    if not qtdir:
        qtdir = detectLatestQtVersion()
    if qtdir:
        env['QT6DIR'] = qtdir

    testenv = env.get('ENV')
    locale = findUtf8Locale()
    if testenv is not None and locale:
        testenv['LC_ALL'] = locale

    # env['QT6_DEBUG'] = True
    env.Tool(
        'qt6',
        toolpath=[
            os.environ.get("SCONS_TOOL_PATH", Path(__file__).parent.parent.parent)
        ],
    )
    env.Append(CXXFLAGS=testCxxFlags(env))

    return env
