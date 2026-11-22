# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

"""SCons.Tool.qt6

Tool-specific initialization for Qt6.

There normally shouldn't be any need to import this module directly.
If placed in an importable site_tools directory, the generic SCons.Tool.Tool()
selection method should work.
"""

import os.path
import re
import subprocess
import sys

import SCons.Action
import SCons.Builder
import SCons.Defaults
import SCons.Scanner
import SCons.Script
import SCons.Tool
import SCons.Util
import SCons.Warnings

class ToolQt6Warning(SCons.Warnings.SConsWarning):
    pass

class GeneratedMocFileNotIncluded(ToolQt6Warning):
    pass

class QtdirNotFound(ToolQt6Warning):
    pass

SCons.Warnings.enableWarningClass(ToolQt6Warning)

qrcinclude_re = re.compile(r'<file[^>]*>([^<]*)</file>', re.MULTILINE)
mocver_re = re.compile(rb'.*(\d+)\.(\d+)\.(\d+).*')

def transformToWinePath(path) :
    pipe = subprocess.Popen('winepath -w "%s"'%path, shell=True, stdout=subprocess.PIPE).stdout
    return pipe.read().strip().replace('\\','/')

def _is_true(value, default=False):
    """Return the boolean meaning of a construction variable value.

    Accepts real booleans as well as the historical ``0``/``1`` (and
    ``true``/``false``) string forms that earlier iterations of Qt tools
    (4 and 5 and maybe 3) supported, so that "porting forward" a build
    script should keep working.  Unrecognised values fall back to *default*,
    matching the way the tool treated them before boolean variables existed.
    Not sure this is actually valuable to keep, but it's here for now.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    text = str(value).strip().lower()
    if text in ('1', 'true', 'yes', 'on'):
        return True
    if text in ('0', 'false', 'no', 'off', ''):
        return False
    try:
        return int(text) != 0
    except ValueError:
        return default

header_extensions = [".h", ".hxx", ".hpp", ".hh"]
if SCons.Util.case_sensitive_suffixes('.h', '.H'):
    header_extensions.append('.H')

# TODO: Use the following two lines if integrated into SCons.
# Use the third line if qt6 is used as an external tool.
# cplusplus = __import__('c++', globals(), locals(), [])
# cxx_suffixes = cplusplus.CXXSuffixes
cxx_suffixes = [".c", ".cxx", ".cpp", ".cc"]

def checkMocIncluded(target, source, env):
    moc = target[0]
    cpp = source[0]
    # looks like cpp.includes is cleared before the build stage :-(
    # not really sure about the path transformations (moc.cwd? cpp.cwd?) :-/
    path = SCons.Defaults.CScan.path_function(env, moc.cwd)
    includes = SCons.Defaults.CScan(cpp, env, path)
    if not moc in includes:
        SCons.Warnings.warn(
            GeneratedMocFileNotIncluded,
            "Generated moc file '%s' is not included by '%s'" %
            (str(moc), str(cpp)))

def find_file(filename, paths, node_factory):
    for dir in paths:
        node = node_factory(filename, dir)
        if node.rexists():
            return node
    return None

class _Automoc:
    """
    Callable class, which works as an emitter for Programs, SharedLibraries and
    StaticLibraries.
    """

    def __init__(self, objBuilderName):
        self.objBuilderName = objBuilderName
        # some regular expressions:
        # Q_OBJECT detection
        self.qo_search = re.compile(r'[^A-Za-z0-9](Q_OBJECT)|(Q_GADGET)[^A-Za-z0-9]')
        # cxx and c comment 'eater'
        self.ccomment = re.compile(r'/\*(.*?)\*/',re.DOTALL)
        self.cxxcomment = re.compile(r'//.*$',re.MULTILINE)
        # we also allow Q_OBJECT in a literal string
        self.literal_qobject = re.compile(r'"[^\n]*(Q_OBJECT)|(Q_GADGET)[^\n]*"')

    def create_automoc_options(self, env):
        """
        Create a dictionary with variables related to Automocing,
        based on the current environment.
        Is executed once in the __call__ routine.
        """
        moc_options = {'auto_scan' : True,
                       'auto_scan_strategy' : 0,
                       'gobble_comments' : False,
                       'debug' : False,
                       'auto_cpppath' : True,
                       'cpppaths' : []}
        moc_options['auto_scan'] = _is_true(
            env.subst('$QT6_AUTOSCAN'), default=True)
        try:
            moc_options['auto_scan_strategy'] = int(env.subst('$QT6_AUTOSCAN_STRATEGY'))
        except ValueError:
            pass
        moc_options['gobble_comments'] = _is_true(
            env.subst('$QT6_GOBBLECOMMENTS'))
        moc_options['debug'] = _is_true(env.subst('$QT6_DEBUG'))
        if moc_options["debug"]:
            print("Automoc debugging turned on.")
        moc_options['auto_cpppath'] = _is_true(
            env.subst('$QT6_AUTOMOC_SCANCPPPATH'), default=True)
        if moc_options['auto_cpppath']:
            paths = env.get('QT6_AUTOMOC_CPPPATH', [])
            if not paths:
                paths = env.get('CPPPATH', [])
            moc_options['cpppaths'].extend(paths)

        return moc_options

    def __automoc_strategy_simple(self, env, moc_options,
                                  cpp, cpp_contents, out_sources):
        """
        Default Automoc strategy (Q_OBJECT driven): detect a header file
        (alongside the current cpp/cxx) that contains a Q_OBJECT
        macro...and MOC it.
        If a Q_OBJECT macro is also found in the cpp/cxx itself,
        it gets MOCed too.
        """

        h = None
        for h_ext in header_extensions:
            # try to find the header file in the corresponding source
            # directory
            hname = self.splitext(cpp.name)[0] + h_ext
            h = find_file(hname, [cpp.get_dir()]+moc_options['cpppaths'], env.File)
            if h:
                if moc_options['debug']:
                    print("scons: qt6: Scanning '%s' (header of '%s')" % (str(h), str(cpp)))
                h_contents = h.get_text_contents()
                if moc_options['gobble_comments']:
                    h_contents = self.ccomment.sub('', h_contents)
                    h_contents = self.cxxcomment.sub('', h_contents)
                h_contents = self.literal_qobject.sub('""', h_contents)
                break
        if not h and moc_options['debug']:
            print("scons: qt6: no header for '%s'." % (str(cpp)))
        if h and self.qo_search.search(h_contents):
            # h file with the Q_OBJECT macro found -> add moc_cpp
            moc_cpp = env.Moc6(h)
            if moc_options['debug']:
                print("scons: qt6: found Q_OBJECT macro in '%s', moc'ing to '%s'" % (str(h), str(moc_cpp)))

            # Now, check whether the corresponding CPP file
            # includes the moc'ed output directly...
            inc_moc_cpp = r'^\s*#\s*include\s+"%s"' % re.escape(str(moc_cpp[0]))
            if cpp and re.search(inc_moc_cpp, cpp_contents, re.MULTILINE):
                if moc_options['debug']:
                    print("scons: qt6: CXX file '%s' directly includes the moc'ed output '%s', no compiling required" % (str(cpp), str(moc_cpp)))
                env.Depends(cpp, moc_cpp)
            else:
                moc_o = self.objBuilder(moc_cpp)
                if moc_options['debug']:
                    print("scons: qt6: compiling '%s' to '%s'" % (str(cpp), str(moc_o)))
                out_sources.extend(moc_o)
        if cpp and self.qo_search.search(cpp_contents):
            # cpp file with Q_OBJECT macro found -> add moc
            # (to be included in cpp)
            moc = env.Moc6(cpp)
            env.Ignore(moc, moc)
            if moc_options['debug']:
                print("scons: qt6: found Q_OBJECT macro in '%s', moc'ing to '%s'" % (str(cpp), str(moc)))

    def __automoc_strategy_include_driven(self, env, moc_options,
                                          cpp, cpp_contents, out_sources):
        """
        Automoc strategy #1 (include driven): searches for "include"
        statements of MOCed files in the current cpp/cxx file.
        This strategy tries to add support for the compilation
        of the qtsolutions...
        """
        if self.splitext(str(cpp))[1] in cxx_suffixes:
            added = False
            h_moc = "%s%s%s" % (env.subst('$QT6_XMOCHPREFIX'),
                                self.splitext(cpp.name)[0],
                                env.subst('$QT6_XMOCHSUFFIX'))
            cxx_moc = "%s%s%s" % (env.subst('$QT6_XMOCCXXPREFIX'),
                                  self.splitext(cpp.name)[0],
                                  env.subst('$QT6_XMOCCXXSUFFIX'))
            inc_h_moc = r'#include\s+"%s"' % h_moc
            inc_cxx_moc = r'#include\s+"%s"' % cxx_moc

            # Search for special includes in qtsolutions style
            if cpp and re.search(inc_h_moc, cpp_contents):
                # cpp file with #include directive for a MOCed header found -> add moc

                # Try to find header file
                h=None
                hname=""
                for h_ext in header_extensions:
                    # Try to find the header file in the
                    # corresponding source directory
                    hname = self.splitext(cpp.name)[0] + h_ext
                    h = find_file(hname, [cpp.get_dir()]+moc_options['cpppaths'], env.File)
                    if h:
                        if moc_options['debug']:
                            print("scons: qt6: Scanning '%s' (header of '%s')" % (str(h), str(cpp)))
                        h_contents = h.get_text_contents()
                        if moc_options['gobble_comments']:
                            h_contents = self.ccomment.sub('', h_contents)
                            h_contents = self.cxxcomment.sub('', h_contents)
                        h_contents = self.literal_qobject.sub('""', h_contents)
                        break
                if not h and moc_options['debug']:
                    print("scons: qt6: no header for '%s'." % (str(cpp)))
                if h and self.qo_search.search(h_contents):
                    # h file with the Q_OBJECT macro found -> add moc_cpp
                    moc_cpp = env.XMoc6(h)
                    env.Ignore(moc_cpp, moc_cpp)
                    added = True
                    # Removing file from list of sources, because it is not to be
                    # compiled but simply included by the cpp/cxx file.
                    for idx, s in enumerate(out_sources):
                        if hasattr(s, "sources") and len(s.sources) > 0 and str(
                            s.sources[0]) == h_moc:
                            out_sources.pop(idx)
                            break
                    if moc_options['debug']:
                        print("scons: qt6: found Q_OBJECT macro in '%s', moc'ing to '%s'" % (str(h), str(h_moc)))
                else:
                    if moc_options['debug']:
                        print("scons: qt6: found no Q_OBJECT macro in '%s', but a moc'ed version '%s' gets included in '%s'" % (str(h), inc_h_moc, cpp.name))

            if cpp and re.search(inc_cxx_moc, cpp_contents):
                # cpp file with #include directive for a MOCed cxx file found -> add moc
                if self.qo_search.search(cpp_contents):
                    moc = env.XMoc6(target=cxx_moc, source=cpp)
                    env.Ignore(moc, moc)
                    added = True
                    if moc_options['debug']:
                        print("scons: qt6: found Q_OBJECT macro in '%s', moc'ing to '%s'" % (str(cpp), str(moc)))
                else:
                    if moc_options['debug']:
                        print("scons: qt6: found no Q_OBJECT macro in '%s', although a moc'ed version '%s' of itself gets included" % (cpp.name, inc_cxx_moc))

            if not added:
                # Fallback to default Automoc strategy (Q_OBJECT driven)
               self.__automoc_strategy_simple(env, moc_options, cpp,
                                              cpp_contents, out_sources)

    def __call__(self, target, source, env):
        """
        Smart autoscan function. Gets the list of objects for the Program
        or Lib. Adds objects and builders for the special qt6 files.
        """
        moc_options = self.create_automoc_options(env)

        # some shortcuts used in the scanner
        self.splitext = SCons.Util.splitext
        self.objBuilder = getattr(env, self.objBuilderName)

        # The following is kind of hacky to get builders working properly (FIXME)
        objBuilderEnv = self.objBuilder.env
        self.objBuilder.env = env
        mocBuilderEnv = env.Moc6.env
        env.Moc6.env = env
        xMocBuilderEnv = env.XMoc6.env
        env.XMoc6.env = env

        # make a deep copy for the result; MocH objects will be appended
        out_sources = source[:]

        for obj in source:
            if not moc_options['auto_scan']:
                break
            if isinstance(obj,str):  # big kludge!
                print("scons: qt6: '%s' MAYBE USING AN OLD SCONS VERSION AND NOT CONVERTED TO 'File'. Discarded." % str(obj))
                continue
            if not obj.has_builder():
                # binary obj file provided
                if moc_options['debug']:
                    print("scons: qt6: '%s' seems to be a binary. Discarded." % str(obj))
                continue
            cpp = obj.sources[0]
            if not self.splitext(str(cpp))[1] in cxx_suffixes:
                if moc_options['debug']:
                    print("scons: qt6: '%s' is no cxx file. Discarded." % str(cpp))
                # c or Fortran source
                continue
            try:
                cpp_contents = cpp.get_text_contents()
            except FileNotFoundError:
                continue  # may be a still not generated source
            if moc_options['gobble_comments']:
                cpp_contents = self.ccomment.sub('', cpp_contents)
                cpp_contents = self.cxxcomment.sub('', cpp_contents)
            cpp_contents = self.literal_qobject.sub('""', cpp_contents)

            if moc_options['auto_scan_strategy'] == 0:
                # Default Automoc strategy (Q_OBJECT driven)
                self.__automoc_strategy_simple(env, moc_options,
                                               cpp, cpp_contents, out_sources)
            else:
                # Automoc strategy #1 (include driven)
                self.__automoc_strategy_include_driven(env, moc_options,
                                                       cpp, cpp_contents, out_sources)

        # restore the original env attributes (FIXME)
        self.objBuilder.env = objBuilderEnv
        env.Moc6.env = mocBuilderEnv
        env.XMoc6.env = xMocBuilderEnv

        # We return the set of source entries as sorted sequence, else
        # the order might accidentally change from one build to another
        # and trigger unwanted rebuilds. For proper sorting, a key function
        # has to be specified...FS.Entry (and Base nodes in general) do not
        # provide a __cmp__, for performance reasons.
        return (target, sorted(set(out_sources), key=lambda entry : str(entry)))

AutomocShared = _Automoc('SharedObject')
AutomocStatic = _Automoc('StaticObject')

def _detect(env):
    """Return the Qt6 installation prefix, if it can be detected."""
    return _detect_qt6(env)[0]


_qt_query_path_keys = (
    'QT_INSTALL_PREFIX',
    'QT_HOST_LIBEXECS',
    'QT_HOST_BINS',
    'QT_INSTALL_HEADERS',
    'QT_INSTALL_LIBS',
)


def _parse_qt_query(output):
    values = {}
    for line in output.splitlines():
        key, separator, value = line.partition(':')
        if separator:
            values[key.strip()] = value.strip()

    version = values.get('QT_VERSION', '')
    if not re.match(r'^6(?:\.\d+){1,2}(?:[-+][A-Za-z0-9._-]+)?$', version):
        return None
    for key in _qt_query_path_keys:
        value = values.get(key, '')
        if not value or not os.path.isabs(value):
            return None
    return values


def _query_qt_paths(env):
    """Query Qt 6 paths, preferring qtpaths and falling back to qmake."""
    query_tools = (
        (('qtpaths6', 'qtpaths-qt6', 'qtpaths'), ['--query']),
        (('qmake6', 'qmake-qt6', 'qmake'), ['-query']),
    )
    for names, arguments in query_tools:
        query_tool = None
        for name in names:
            query_tool = env.WhereIs(name)
            if query_tool:
                break
        if not query_tool:
            continue
        try:
            output = subprocess.check_output(
                [query_tool] + arguments,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
            )
        except (OSError, subprocess.SubprocessError, UnicodeError):
            continue
        paths = _parse_qt_query(output)
        if paths:
            return paths
    return None


def _detect_qt6(env):
    """Return the Qt6 prefix and optional paths reported by its query tool."""
    for name in ('QT6DIR', 'QTDIR'):
        qtdir = env.get(name)
        if qtdir:
            return qtdir, None

    qtdir = os.environ.get('QT6DIR')
    if qtdir:
        return qtdir, None

    qt_paths = _query_qt_paths(env)
    if qt_paths:
        return qt_paths['QT_INSTALL_PREFIX'], qt_paths

    qtdir = os.environ.get('QTDIR')
    if qtdir:
        return qtdir, None

    moc = env.WhereIs('moc-qt6') or env.WhereIs('moc6') or env.WhereIs('moc')
    if moc:
        vernumber = subprocess.check_output([moc, '-v'], stderr=subprocess.STDOUT)
        vernumber = mocver_re.match(vernumber)
        if vernumber:
            vernumber = [ int(x) for x in vernumber.groups() ]
            if vernumber < [6, 0, 0]:
                vernumber = '.'.join([str(x) for x in vernumber])
                moc = None
                SCons.Warnings.warn(
                    QtdirNotFound,
                    "QT6DIR variable not defined, and detected moc is for Qt %s" % vernumber)
        if moc is not None:
          print("moc=%s" % moc)
          QT6DIR = os.path.dirname(os.path.dirname(moc))
          SCons.Warnings.warn(
              QtdirNotFound,
              "QT6DIR variable is not defined, using moc executable as a hint (QT6DIR=%s)" % QT6DIR)
          return QT6DIR, None

    raise SCons.Errors.StopError(
        QtdirNotFound,
        "Could not detect Qt 6 installation")


def __scanResources(node, env, path, arg):
    # Helper function for scanning .qrc resource files
    # I've been careful on providing names relative to the qrc file
    # If that was not needed this code could be simplified a lot
    def recursiveFiles(basepath, path) :
        result = []
        for item in os.listdir(os.path.join(basepath, path)) :
            itemPath = os.path.join(path, item)
            if os.path.isdir(os.path.join(basepath, itemPath)) :
                result += recursiveFiles(basepath, itemPath)
            else:
                result.append(itemPath)
        return result
    # we assume the default XML encoding (utf-8) here
    contents = node.get_contents().decode('utf-8')
    includes = qrcinclude_re.findall(contents)
    qrcpath = os.path.dirname(node.path)
    dirs = [included for included in includes if os.path.isdir(os.path.join(qrcpath,included))]
    # dirs need to include files recursively
    for dir in dirs :
        includes.remove(dir)
        includes+=recursiveFiles(qrcpath,dir)
    return includes

#
# Scanners
#
__qrcscanner = SCons.Scanner.Scanner(name = 'qrcfile',
    function = __scanResources,
    argument = None,
    skeys = ['.qrc'])

#
# Emitters
#
def __qrc_path(head, prefix, tail, suffix):
    if head:
        if tail:
            return os.path.join(head, "%s%s%s" % (prefix, tail, suffix))
        else:
            return "%s%s%s" % (prefix, head, suffix)
    else:
        return "%s%s%s" % (prefix, tail, suffix)
def __qrc_emitter(target, source, env):
    sourceBase, sourceExt = os.path.splitext(SCons.Util.to_String(source[0]))
    sHead = None
    sTail = sourceBase
    if sourceBase:
        sHead, sTail = os.path.split(sourceBase)

    t = __qrc_path(sHead, env.subst('$QT6_QRCCXXPREFIX'),
                   sTail, env.subst('$QT6_QRCCXXSUFFIX'))

    return t, source

#
# Action generators
#
def __moc_generator_from_h(source, target, env, for_signature):
    pass_defines = _is_true(env.subst('$QT6_CPPDEFINES_PASSTOMOC'))

    if pass_defines:
        return '$QT6_MOC $QT6_MOCDEFINES $QT6_MOCFROMHFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE'
    else:
        return '$QT6_MOC $QT6_MOCFROMHFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE'

def __moc_generator_from_cxx(source, target, env, for_signature):
    pass_defines = _is_true(env.subst('$QT6_CPPDEFINES_PASSTOMOC'))
    if pass_defines:
        return ['$QT6_MOC $QT6_MOCDEFINES $QT6_MOCFROMCXXFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE',
                SCons.Action.Action(checkMocIncluded,None)]
    else:
        return ['$QT6_MOC $QT6_MOCFROMCXXFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE',
                SCons.Action.Action(checkMocIncluded,None)]

def __mocx_generator_from_h(source, target, env, for_signature):
    pass_defines = _is_true(env.subst('$QT6_CPPDEFINES_PASSTOMOC'))

    if pass_defines:
        return '$QT6_MOC $QT6_MOCDEFINES $QT6_MOCFROMHFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE'
    else:
        return '$QT6_MOC $QT6_MOCFROMHFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE'

def __mocx_generator_from_cxx(source, target, env, for_signature):
    pass_defines = _is_true(env.subst('$QT6_CPPDEFINES_PASSTOMOC'))

    if pass_defines:
        return ['$QT6_MOC $QT6_MOCDEFINES $QT6_MOCFROMCXXFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE',
                SCons.Action.Action(checkMocIncluded,None)]
    else:
        return ['$QT6_MOC $QT6_MOCFROMCXXFLAGS $QT6_MOCINCFLAGS -o $TARGET $SOURCE',
                SCons.Action.Action(checkMocIncluded,None)]

def __qrc_generator(source, target, env, for_signature):
    name_defined = False
    try:
        if env.subst('$QT6_QRCFLAGS').find('-name') >= 0:
            name_defined = True
    except ValueError:
        pass

    if name_defined:
        return '$QT6_RCC $QT6_QRCFLAGS $SOURCE -o $TARGET'
    else:
        qrc_suffix = env.subst('$QT6_QRCSUFFIX')
        src = str(source[0])
        head, tail = os.path.split(src)
        if tail:
            src = tail
        qrc_suffix = env.subst('$QT6_QRCSUFFIX')
        if src.endswith(qrc_suffix):
            qrc_stem = src[:-len(qrc_suffix)]
        else:
            qrc_stem = src
        return '$QT6_RCC $QT6_QRCFLAGS -name %s $SOURCE -o $TARGET' % qrc_stem

class MocSourceScanner:
    def __init__(self):
        self.exclude_builder = None

    # Scanner function, exclude the built file from the dependencies
    def __call__(self, node, env, path):
        args = (node, env, path)
        #print("scan_func(%s)" % ([str(x) for x in args]))
        res = SCons.Script.SourceFileScanner(*args)
        #print([(x.builder, self.exclude_builder, x.builder.get_name(env)) for x in res if x.has_builder()])
        res = [x for x in res if (not x.has_builder()) or (x.builder is not self.exclude_builder)]
        #print([str(x) for x in res])
        return res


#
# Builders
#
__ts_builder = SCons.Builder.Builder(
        action = SCons.Action.Action('$QT6_LUPDATECOM','$QT6_LUPDATECOMSTR'),
        suffix = '.ts',
        source_factory = SCons.Node.FS.Entry)
__qm_builder = SCons.Builder.Builder(
        action = SCons.Action.Action('$QT6_LRELEASECOM','$QT6_LRELEASECOMSTR'),
        src_suffix = '.ts',
        suffix = '.qm')
__qrc_builder = SCons.Builder.Builder(
        action = SCons.Action.CommandGeneratorAction(__qrc_generator, {'cmdstr':'$QT6_QRCCOMSTR'}),
        source_scanner = __qrcscanner,
        src_suffix = '$QT6_QRCSUFFIX',
        suffix = '$QT6_QRCCXXSUFFIX',
        prefix = '$QT6_QRCCXXPREFIX',
        single_source = True)
__ex_moc_scanner = MocSourceScanner()
__ex_moc_builder = SCons.Builder.Builder(
        action = SCons.Action.CommandGeneratorAction(__moc_generator_from_h, {'cmdstr':'$QT6_MOCCOMSTR'}),
        source_scanner = SCons.Scanner.Scanner(function=__ex_moc_scanner)
        )
__ex_moc_scanner.exclude_builder = __ex_moc_builder

__ex_uic_builder = SCons.Builder.Builder(
        action = SCons.Action.Action('$QT6_UICCOM', '$QT6_UICCOMSTR'),
        src_suffix = '.ui')


#
# Wrappers (pseudo-Builders)
#
def Ts6(env, target, source=None, *args, **kw):
    """
    A pseudo-Builder wrapper around the LUPDATE executable of Qt6.
        lupdate [options] [source-file|path]... -ts ts-files
    """
    if not SCons.Util.is_List(target):
        target = [target]
    if not source:
        source = target[:]
    if not SCons.Util.is_List(source):
        source = [source]

    # Check QT6_CLEAN_TS and use NoClean() function
    clean_ts = _is_true(env.subst('$QT6_CLEAN_TS'))

    result = []
    for t in target:
        obj = __ts_builder.__call__(env, t, source, **kw)
        # Prevent deletion of the .ts file, unless explicitly specified
        if not clean_ts:
            env.NoClean(obj)
        # Always make our target "precious", such that it is not deleted
        # prior to a rebuild
        env.Precious(obj)
        # Add to resulting target list
        result.extend(obj)

    return result

def Qm6(env, target, source=None, *args, **kw):
    """
    A pseudo-Builder wrapper around the LRELEASE executable of Qt6.
        lrelease [options] ts-files [-qm qm-file]
    """
    if not SCons.Util.is_List(target):
        target = [target]
    if not source:
        source = target[:]
    if not SCons.Util.is_List(source):
        source = [source]

    result = []
    for t in target:
        result.extend(__qm_builder.__call__(env, t, source, **kw))

    return result

def Qrc6(env, target, source=None, *args, **kw):
    """
    A pseudo-Builder wrapper around the RCC executable of Qt6.
        rcc [options] qrc-files -o out-file
    """
    if not SCons.Util.is_List(target):
        target = [target]
    if not source:
        source = target[:]
    if not SCons.Util.is_List(source):
        source = [source]

    result = []
    for t, s in zip(target, source):
        result.extend(__qrc_builder.__call__(env, t, s, **kw))

    return result

def ExplicitMoc6(env, target, source, *args, **kw):
    """
    A pseudo-Builder wrapper around the MOC executable of Qt6.
        moc [options] <header-file>
    """
    if not SCons.Util.is_List(target):
        target = [target]
    if not SCons.Util.is_List(source):
        source = [source]

    result = []
    for t in target:
        # Is it a header or a cxx file?
        result.extend(__ex_moc_builder.__call__(env, t, source, **kw))

    return result

def ExplicitUic6(env, target, source, *args, **kw):
    """
    A pseudo-Builder wrapper around the UIC executable of Qt6.
        uic [options] <uifile>
    """
    if not SCons.Util.is_List(target):
        target = [target]
    if not SCons.Util.is_List(source):
        source = [source]

    result = []
    for t in target:
        result.extend(__ex_uic_builder.__call__(env, t, source, **kw))

    return result

def generate(env):
    """Add Builders and construction variables for qt6 to an Environment."""

    qtdir, qt_paths = _detect_qt6(env)
    qt_paths = qt_paths or {}

    suffixes = [
        '-qt6',
        '-qt6.exe',
        '6',
        '6.exe',
        '',
        '.exe',
    ]
    command_suffixes = ['-qt6', '6', '']

    def locateQt6Command(env, command, required=True):
        triedPaths = []
        search_paths = (
            ('QT6_HOST_LIBEXECS', 'QT_HOST_LIBEXECS', 'libexec'),
            ('QT6_HOST_BINS', 'QT_HOST_BINS', 'bin'),
        )
        directories = []
        for variable, query_key, legacy_subdir in search_paths:
            directory = env.get(variable)
            if directory:
                directory = env.subst(directory)
            else:
                directory = qt_paths.get(query_key)
                if not directory:
                    directory = os.path.join(qtdir, legacy_subdir)
            if directory not in directories:
                directories.append(directory)

        for suffix in suffixes:
            for directory in directories:
                fullpath = os.path.join(directory, command + suffix)
                if os.access(fullpath, os.X_OK):
                    return fullpath
                triedPaths.append(fullpath)

        fullpath = env.Detect([command+s for s in command_suffixes])
        if fullpath is not None:
            return fullpath
        if not required:
            return ''

        raise Exception("Qt6 command '" + command + "' not found. Tried: " + ', '.join(triedPaths))

    CLVar = SCons.Util.CLVar
    Action = SCons.Action.Action
    Builder = SCons.Builder.Builder

    env['QT6DIR'] = qtdir
    env.SetDefault(
        QT6DIR=qtdir,
        QT6_HOST_LIBEXECS=qt_paths.get(
            'QT_HOST_LIBEXECS', os.path.join('$QT6DIR', 'libexec')),
        QT6_HOST_BINS=qt_paths.get(
            'QT_HOST_BINS', os.path.join('$QT6DIR', 'bin')),
        QT6_INSTALL_HEADERS=qt_paths.get(
            'QT_INSTALL_HEADERS', os.path.join('$QT6DIR', 'include')),
        QT6_INSTALL_LIBS=qt_paths.get(
            'QT_INSTALL_LIBS', os.path.join('$QT6DIR', 'lib')),
        QT6_BINPATH='$QT6_HOST_BINS',
    )

    # TODO: This is not reliable to QT6DIR value changes but needed in order to support '-qt6' variants
    command_defaults = {
        'QT6_MOC': ('moc', True),
        'QT6_UIC': ('uic', True),
        'QT6_RCC': ('rcc', True),
        'QT6_LUPDATE': ('lupdate', False),
        'QT6_LRELEASE': ('lrelease', False),
    }
    for variable, (command, required) in command_defaults.items():
        if env.get(variable) is None:
            env.SetDefault(**{
                variable: locateQt6Command(env, command, required),
            })

    env.SetDefault(
        QT6_AUTOSCAN = True, # Should the qt6 tool try to figure out, which sources are to be moc'ed?
        QT6_AUTOSCAN_STRATEGY = 0, # While scanning for files to moc, should we search for includes in qtsolutions style?
        QT6_GOBBLECOMMENTS = False, # If True, comments are removed before scanning cxx/h files.
        QT6_CPPDEFINES_PASSTOMOC = True, # If True, all CPPDEFINES get passed to the moc executable.
        QT6_CLEAN_TS = False, # If True, translation files (.ts) get cleaned on 'scons -c'
        QT6_AUTOMOC_SCANCPPPATH = True, # If True, the CPPPATHs (or QT6_AUTOMOC_CPPPATH) get scanned for moc'able files
        QT6_DEBUG = False, # If True, print debugging information while scanning for moc files.
        QT6_AUTOMOC_CPPPATH = [], # Alternative paths that get scanned for moc files

        # Some Qt6 specific flags. I don't expect someone wants to
        # manipulate those ...
        QT6_UICFLAGS = CLVar(''),
        QT6_MOCFROMHFLAGS = CLVar(''),
        QT6_MOCFROMCXXFLAGS = CLVar('-i'),
        QT6_QRCFLAGS = '',
        QT6_LUPDATEFLAGS = '',
        QT6_LRELEASEFLAGS = '',

        # suffixes/prefixes for the headers / sources to generate
        QT6_UISUFFIX = '.ui',
        QT6_UICDECLPREFIX = 'ui_',
        QT6_UICDECLSUFFIX = '.h',
        QT6_MOCINCPREFIX = '-I',
        QT6_MOCHPREFIX = 'moc_',
        QT6_MOCHSUFFIX = '$CXXFILESUFFIX',
        QT6_MOCCXXPREFIX = '',
        QT6_MOCCXXSUFFIX = '.moc',
        QT6_QRCSUFFIX = '.qrc',
        QT6_QRCCXXSUFFIX = '$CXXFILESUFFIX',
        QT6_QRCCXXPREFIX = 'qrc_',
        QT6_MOCDEFPREFIX = '-D',
        QT6_MOCDEFSUFFIX = '',
        QT6_MOCDEFINES = '${_defines(QT6_MOCDEFPREFIX, CPPDEFINES, QT6_MOCDEFSUFFIX, __env__, TARGET, SOURCE)}',
        QT6_MOCCPPPATH = [],
        QT6_MOCINCFLAGS = '$( ${_concat(QT6_MOCINCPREFIX, QT6_MOCCPPPATH, INCSUFFIX, __env__, RDirs)} $)',

        # Commands for the qt6 support ...
        QT6_UICCOM = '$QT6_UIC $QT6_UICFLAGS -o $TARGET $SOURCE',
        QT6_LUPDATECOM = '$QT6_LUPDATE $QT6_LUPDATEFLAGS $SOURCES -ts $TARGET',
        QT6_LRELEASECOM = '$QT6_LRELEASE $QT6_LRELEASEFLAGS -qm $TARGET $SOURCES',

        # Specialized variables for the Extended Automoc support
        # (Strategy #1 for qtsolutions)
        QT6_XMOCHPREFIX = 'moc_',
        QT6_XMOCHSUFFIX = '.cpp',
        QT6_XMOCCXXPREFIX = '',
        QT6_XMOCCXXSUFFIX = '.moc',

        )

    env.AddMethod(Ts6, "Ts6")
    env.AddMethod(Qm6, "Qm6")
    env.AddMethod(Qrc6, "Qrc6")
    env.AddMethod(ExplicitMoc6, "ExplicitMoc6")
    env.AddMethod(ExplicitUic6, "ExplicitUic6")

    # Interface builder
    uic6builder = Builder(
        action = SCons.Action.Action('$QT6_UICCOM', '$QT6_UICCOMSTR'),
        src_suffix='$QT6_UISUFFIX',
        suffix='$QT6_UICDECLSUFFIX',
        prefix='$QT6_UICDECLPREFIX',
        single_source = True
        # TODO: Consider the uiscanner on new scons version
        )
    env['BUILDERS']['Uic6'] = uic6builder

    # Metaobject builder
    mocScanner = MocSourceScanner()
    mocBld = Builder(action={}, prefix={}, suffix={}, source_scanner=SCons.Scanner.Scanner(function=mocScanner))
    for h in header_extensions:
        act = SCons.Action.CommandGeneratorAction(__moc_generator_from_h, {'cmdstr':'$QT6_MOCCOMSTR'})
        mocBld.add_action(h, act)
        mocBld.prefix[h] = '$QT6_MOCHPREFIX'
        mocBld.suffix[h] = '$QT6_MOCHSUFFIX'
    for cxx in cxx_suffixes:
        act = SCons.Action.CommandGeneratorAction(__moc_generator_from_cxx, {'cmdstr':'$QT6_MOCCOMSTR'})
        mocBld.add_action(cxx, act)
        mocBld.prefix[cxx] = '$QT6_MOCCXXPREFIX'
        mocBld.suffix[cxx] = '$QT6_MOCCXXSUFFIX'
    env['BUILDERS']['Moc6'] = mocBld
    mocScanner.exclude_builder = mocBld.builder

    # Metaobject builder for the extended auto scan feature
    # (Strategy #1 for qtsolutions)
    xMocBld = Builder(action={}, prefix={}, suffix={})
    for h in header_extensions:
        act = SCons.Action.CommandGeneratorAction(__mocx_generator_from_h, {'cmdstr':'$QT6_MOCCOMSTR'})
        xMocBld.add_action(h, act)
        xMocBld.prefix[h] = '$QT6_XMOCHPREFIX'
        xMocBld.suffix[h] = '$QT6_XMOCHSUFFIX'
    for cxx in cxx_suffixes:
        act = SCons.Action.CommandGeneratorAction(__mocx_generator_from_cxx, {'cmdstr':'$QT6_MOCCOMSTR'})
        xMocBld.add_action(cxx, act)
        xMocBld.prefix[cxx] = '$QT6_XMOCCXXPREFIX'
        xMocBld.suffix[cxx] = '$QT6_XMOCCXXSUFFIX'
    env['BUILDERS']['XMoc6'] = xMocBld

    # Add the Qrc6 action to the CXX file builder (registers the
    # *.qrc extension with the Environment)
    cfile_builder, cxxfile_builder = SCons.Tool.createCFileBuilders(env)
    qrc_act = SCons.Action.CommandGeneratorAction(__qrc_generator, {'cmdstr':'$QT6_QRCCOMSTR'})
    cxxfile_builder.add_action('$QT6_QRCSUFFIX', qrc_act)
    cxxfile_builder.add_emitter('$QT6_QRCSUFFIX', __qrc_emitter)

    # We use the emitters of Program / StaticLibrary / SharedLibrary
    # to scan for moc'able files.
    # We can't refer to the builders directly, we have to fetch them
    # as Environment attributes because that sets them up to be called
    # correctly later by our emitter.
    env.AppendUnique(PROGEMITTER =[AutomocStatic],
                     SHLIBEMITTER=[AutomocShared],
                     LIBEMITTER  =[AutomocStatic],
                    )

    # TODO: Does dbusxml2cpp need an adapter
    env.AddMethod(enable_modules, "EnableQt6Modules")

def _module_define(module):
    """Return the QT_*_LIB preprocessor define Qt uses for a module."""
    name = module[2:] if module.startswith('Qt') else module
    if name == 'Test':
        # Qt Test is the odd one out: its define is QT_TESTLIB_LIB.
        name = 'TestLib'
    return 'QT_%s_LIB' % name.upper()

def enable_modules(self, modules, debug=False, crosscompiling=False) :
    validModules = [
        # Qt Essentials
        'QtCore',
        'QtDBus',
        'QtGui',
        'QtNetwork',
        'QtQml',
        'QtQmlCore',
        'QtQmlModels',
        'QtQmlNetwork',
        'QtQmlWorkerScript',
        'QtQuick',
        'QtQuickControls2',
        'QtQuickTest',
        'QtSql',
        'QtTest',
        'QtWidgets',
        # Qt Add-Ons
        'QtBluetooth',
        'QtCanvasPainter',
        'QtCharts',
        'QtCoap',
        'QtConcurrent',
        'QtCore5Compat',
        'QtDataVisualization',
        'QtGraphs',
        'QtGraphsWidgets',
        'QtGrpc',
        'QtHelp',
        'QtHttpServer',
        'QtLocation',
        'QtLottie',
        'QtMqtt',
        'QtMultimedia',
        'QtMultimediaWidgets',
        'QtNetworkAuth',
        'QtNfc',
        'QtOpenGL',
        'QtOpenGLWidgets',
        'QtOpcUa',
        'QtPositioning',
        'QtPrintSupport',
        'QtProtobuf',
        'QtQmlCompiler',
        'QtQmlDesignSupport',
        'QtQmlXmlListModel',
        'QtQuick3D',
        'QtQuick3DPhysics',
        'QtQuickDialogs2',
        'QtQuickEffects',
        'QtQuickLayouts',
        'QtQuickParticles',
        'QtQuickShapes',
        'QtQuickTemplates2',
        'QtQuickTimeline',
        'QtQuickWidgets',
        'QtRemoteObjects',
        'QtScxml',
        'QtSensors',
        'QtSerialBus',
        'QtSerialPort',
        'QtShaderTools',
        'QtSpatialAudio',
        'QtStateMachine',
        'QtSvg',
        'QtSvgWidgets',
        'QtTaskTree',
        'QtTextToSpeech',
        'QtUiTools',
        'QtVirtualKeyboard',
        'QtWaylandCompositor',
        'QtWebChannel',
        'QtWebSockets',
        'QtWebView',
        'QtXml',
        # Qt Tools and deprecated add-ons
        'Qt3DCore',
        'Qt3DRender',
        'Qt3DInput',
        'Qt3DLogic',
        'Qt3DAnimation',
        'Qt3DExtras',
        'QtAxContainer',
        'QtAxServer',
        'QtDesigner',
        'QtDesignerComponents',
        # Qt Extension Modules
        'QtPdf',
        'QtPdfWidgets',
        'QtWebEngineCore',
        'QtWebEngineQuick',
        'QtWebEngineWidgets',
        ]
    staticModules = [
    ]
    invalidModules=[]
    for module in modules:
        if module not in validModules :
            invalidModules.append(module)
    if invalidModules :
        raise Exception("Modules %s are not Qt6 modules. Valid Qt6 modules are: %s"% (
            str(invalidModules),str(validModules)))

    for module in modules :
        self.AppendUnique(CPPDEFINES=[_module_define(module)])
    debugSuffix = ''
    if sys.platform in ["win32", "darwin", "linux2", "linux"] or crosscompiling :
        if crosscompiling:
            transformedQtdir = transformToWinePath(self['QT6DIR'])
            self['QT6_MOC'] = "QT6DIR=%s %s"%( transformedQtdir, self['QT6_MOC'])
        self.AppendUnique(CPPPATH=['$QT6_INSTALL_HEADERS'])
        try:
            modules.remove("QtDBus")
        except ValueError:
            pass
        if debug : debugSuffix = 'd'
        # if sys.platform == "win32": self.AppendUnique(LIBS=['qtmain'+debugSuffix])
        self.AppendUnique(LIBS=[lib.replace("Qt","Qt6")+debugSuffix for lib in modules if lib not in staticModules])
        self.PrependUnique(LIBS=[lib+debugSuffix for lib in modules if lib in staticModules])
        if 'QtOpenGL' in modules:
            self.AppendUnique(LIBS=['opengl32'])
        self.AppendUnique(CPPPATH=[
            os.path.join('$QT6_INSTALL_HEADERS', module) for module in modules
        ])
        if crosscompiling :
            transformedHeaders = transformToWinePath(
                self.subst('$QT6_INSTALL_HEADERS')
            )
            self["QT6_MOCCPPPATH"] = [
                path.replace('$QT6_INSTALL_HEADERS', transformedHeaders)
                    .replace('$QT6DIR', transformedQtdir)
                for path in self['CPPPATH']
            ]
        else :
            self["QT6_MOCCPPPATH"] = self["CPPPATH"]
        self.AppendUnique(LIBPATH=['$QT6_INSTALL_LIBS'])
        if _is_true(self.get('QT6_DEBUG', False)):
            print("CPPPATH=%s" % self.subst("$CPPPATH"))
            print("LIBPATH=%s" % self.subst("$LIBPATH"))
            print("LIBS=%s" % self.subst("$LIBS"))
        return

    # The MscOS code needs further investigation, didn't work as expected
    # (this same comment and stanza appears in the contrib qt4 and qt5 tools)
    # if sys.platform=="darwin" :
    #     # TODO: Test debug version on Mac
    #     self.AppendUnique(LIBPATH=[os.path.join('$QT6DIR','lib')])
    #     self.AppendUnique(LINKFLAGS="-F$QT6DIR/lib")
    #     self.AppendUnique(LINKFLAGS="-L$QT6DIR/lib")  # TODO clean!
    #     if debug : debugSuffix = 'd'
    #     for module in modules :
    #         # self.AppendUnique(CPPPATH=[os.path.join("$QT6DIR","include")])
    #         # self.AppendUnique(CPPPATH=[os.path.join("$QT6DIR","include",module)])
    #         # port qt6-mac:
    #         self.AppendUnique(CPPPATH=[os.path.join("$QT6DIR","include", "qt6")])
    #         self.AppendUnique(CPPPATH=[os.path.join("$QT6DIR","include", "qt6", module)])
    #         if module in staticModules :
    #             self.AppendUnique(LIBS=[module+debugSuffix])  # TODO: Add the debug suffix
    #             self.AppendUnique(LIBPATH=[os.path.join("$QT6DIR","lib")])
    #         else :
    #             # self.Append(LINKFLAGS=['-framework', module])
    #             # port qt6-mac:
    #             self.Append(LIBS=module)
    #     if 'QtOpenGL' in modules:
    #         self.AppendUnique(LINKFLAGS="-F/System/Library/Frameworks")
    #         self.Append(LINKFLAGS=['-framework', 'AGL'])  # TODO ughly kludge to avoid quotes
    #         self.Append(LINKFLAGS=['-framework', 'OpenGL'])
    #     self["QT6_MOCCPPPATH"] = self["CPPPATH"]
    #     return
# This should work for mac but doesn't
#    env.AppendUnique(FRAMEWORKPATH=[os.path.join(env['QT6DIR'],'lib')])
#    env.AppendUnique(FRAMEWORKS=['QtCore','QtGui','QtOpenGL', 'AGL'])

def exists(env):
    return _detect(env)
