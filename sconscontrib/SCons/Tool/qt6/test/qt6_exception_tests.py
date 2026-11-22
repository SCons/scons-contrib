# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import SCons.Node.FS

import site_scons.site_tools.qt6 as qt6


class _DummyNode:
    def __init__(self, name, contents=None, error=None):
        self.name = name
        self.contents = contents
        self.error = error

    def __str__(self):
        return self.name

    def get_text_contents(self):
        if self.error:
            raise self.error
        return self.contents

    def get_dir(self):
        return 'src'


class _DummyObject:
    def __init__(self, source):
        self.sources = [source]

    def has_builder(self):
        return True


class _DummyBuilder:
    def __init__(self, result=None):
        self.env = None
        self.calls = 0
        self.result = [] if result is None else result

    def __call__(self, *args, **kwargs):
        self.calls += 1
        return self.result


class _AutomocEnvironment:
    def __init__(self, strategy=0, gobble_comments=1):
        self.values = {
            'QT6_AUTOSCAN': '1',
            'QT6_AUTOSCAN_STRATEGY': str(strategy),
            'QT6_GOBBLECOMMENTS': str(gobble_comments),
            'QT6_DEBUG': '0',
            'QT6_AUTOMOC_SCANCPPPATH': '1',
            'QT6_AUTOMOC_CPPPATH': [],
            'CPPPATH': [],
            'QT6_XMOCHPREFIX': 'moc_',
            'QT6_XMOCHSUFFIX': '.cpp',
            'QT6_XMOCCXXPREFIX': '',
            'QT6_XMOCCXXSUFFIX': '.moc',
        }
        self.ObjBuilder = _DummyBuilder()
        self.Moc6 = _DummyBuilder()
        self.XMoc6 = _DummyBuilder()
        self.File = Mock()

    def get(self, name, default=None):
        return self.values.get(name, default)

    def subst(self, value):
        return self.values[value.strip('$')]

    def Ignore(self, *args):
        pass

    def Depends(self, *args):
        pass


class _ModuleEnvironment(dict):
    def __init__(self, fail_on_defines=False):
        super().__init__(QT6DIR='/qt', CPPPATH=[])
        self.fail_on_defines = fail_on_defines

    def AppendUnique(self, **kwargs):
        if self.fail_on_defines and 'CPPDEFINES' in kwargs:
            raise RuntimeError('AppendUnique failed')
        for key, values in kwargs.items():
            current = self.setdefault(key, [])
            if not isinstance(values, list):
                values = [values]
            for value in values:
                if value not in current:
                    current.append(value)

    def PrependUnique(self, **kwargs):
        for key, values in kwargs.items():
            current = self.setdefault(key, [])
            if not isinstance(values, list):
                values = [values]
            for value in reversed(values):
                if value not in current:
                    current.insert(0, value)


class Qt6ExceptionTests(unittest.TestCase):
    def _scan_files(self, cpp_name, cpp_contents, header_contents=None,
                    strategy=0, gobble_comments=1, encoding='utf-8',
                    strategy_mock=None):
        with tempfile.TemporaryDirectory() as workdir:
            cpp_path = Path(workdir, cpp_name)
            cpp_path.parent.mkdir(parents=True, exist_ok=True)
            cpp_path.write_bytes(cpp_contents.encode(encoding))
            if header_contents is not None:
                cpp_path.with_suffix('.h').write_bytes(
                    header_contents.encode(encoding)
                )

            fs = SCons.Node.FS.FS(workdir)
            cpp = fs.File(cpp_name)
            env = _AutomocEnvironment(strategy, gobble_comments)
            env.Moc6.result = [
                _DummyNode('moc_%s.cpp' % cpp_path.stem)
            ]
            env.File = lambda filename, directory: directory.File(filename)
            automoc = qt6._Automoc('ObjBuilder')

            if strategy_mock:
                method = ('_Automoc__automoc_strategy_simple' if strategy == 0
                          else '_Automoc__automoc_strategy_include_driven')
                with patch.object(automoc, method, strategy_mock):
                    automoc(['target'], [_DummyObject(cpp)], env)
            else:
                automoc(['target'], [_DummyObject(cpp)], env)

            return env

    def test_scanning_gobbles_text_contents(self):
        strategy = Mock()
        self._scan_files(
            'sample.cpp',
            '/* Q_OBJECT */\nint main() {} // Q_OBJECT\n',
            strategy_mock=strategy,
        )

        strategy.assert_called_once()
        cpp_contents = strategy.call_args.args[3]
        self.assertIsInstance(cpp_contents, str)
        self.assertNotIn('Q_OBJECT', cpp_contents)

    def test_scanning_preserves_comments_when_gobbling_is_disabled(self):
        strategy = Mock()
        self._scan_files(
            'sample.cpp', '/* Q_OBJECT */\n', gobble_comments=0,
            strategy_mock=strategy,
        )

        self.assertIn('Q_OBJECT', strategy.call_args.args[3])

    def test_missing_source_is_skipped(self):
        cpp = _DummyNode('sample.cpp', error=FileNotFoundError())
        automoc = qt6._Automoc('ObjBuilder')
        env = _AutomocEnvironment()
        strategy = Mock()

        with patch.object(
            automoc, '_Automoc__automoc_strategy_simple', strategy
        ):
            automoc(['target'], [_DummyObject(cpp)], env)

        strategy.assert_not_called()

    def test_unexpected_source_error_propagates(self):
        cpp = _DummyNode('sample.cpp', error=RuntimeError('read failed'))
        automoc = qt6._Automoc('ObjBuilder')
        env = _AutomocEnvironment()

        with self.assertRaisesRegex(RuntimeError, 'read failed'):
            automoc(['target'], [_DummyObject(cpp)], env)

    def test_include_driven_scan_gobbles_text_header_contents(self):
        env = self._scan_files(
            'sample.cpp', '#include "moc_sample.cpp"\n',
            header_contents='/* Q_OBJECT */\n', strategy=1,
        )

        self.assertEqual(env.XMoc6.calls, 0)
        self.assertEqual(env.Moc6.calls, 0)

    def test_include_driven_scan_supports_non_ascii_names(self):
        env = self._scan_files(
            'sample-é.cpp', '#include "moc_sample-é.cpp"\n',
            header_contents='class Sample { Q_OBJECT };\n', strategy=1,
        )

        self.assertEqual(env.XMoc6.calls, 1)

    def test_simple_scan_decodes_bom_encoded_contents(self):
        env = self._scan_files(
            'sample.cpp', 'int main() {}\n',
            header_contents='class Sample { Q_OBJECT };\n', encoding='utf-16',
        )

        self.assertEqual(env.Moc6.calls, 1)

    def test_simple_scan_tracks_direct_moc_include(self):
        env = _AutomocEnvironment()
        env.Moc6.result = [_DummyNode('moc_sample.cpp')]
        env.Depends = Mock()

        with tempfile.TemporaryDirectory() as workdir:
            Path(workdir, 'sample.cpp').write_text(
                '#include "moc_sample.cpp"\n', encoding='utf-8'
            )
            Path(workdir, 'sample.h').write_text(
                'class Sample { Q_OBJECT };\n', encoding='utf-8'
            )
            fs = SCons.Node.FS.FS(workdir)
            cpp = fs.File('sample.cpp')
            env.File = lambda filename, directory: directory.File(filename)
            automoc = qt6._Automoc('ObjBuilder')
            automoc(['target'], [_DummyObject(cpp)], env)

        env.Depends.assert_called_once()

    def test_is_true_accepts_booleans_and_legacy_values(self):
        cases = [
            (True, True),
            (False, False),
            (1, True),
            (0, False),
            ('1', True),
            ('0', False),
            ('true', True),
            ('False', False),
            ('yes', True),
            ('no', False),
            ('on', True),
            ('off', False),
            ('', False),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertIs(qt6._is_true(value), expected)

    def test_is_true_uses_default_for_unknown_values(self):
        self.assertIs(qt6._is_true('maybe'), False)
        self.assertIs(qt6._is_true('maybe', default=True), True)

    def _automoc_options(self, **values):
        env = _AutomocEnvironment()
        env.values.update(values)
        return qt6._Automoc('ObjBuilder').create_automoc_options(env)

    def test_automoc_options_accept_boolean_values(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            options = self._automoc_options(
                QT6_AUTOSCAN=False,
                QT6_GOBBLECOMMENTS=True,
                QT6_DEBUG=True,
                QT6_AUTOMOC_SCANCPPPATH=False,
            )

        self.assertFalse(options['auto_scan'])
        self.assertTrue(options['gobble_comments'])
        self.assertTrue(options['debug'])
        self.assertFalse(options['auto_cpppath'])
        self.assertEqual(options['cpppaths'], [])
        self.assertIn('Automoc debugging turned on.', output.getvalue())

    def test_automoc_options_accept_legacy_integer_values(self):
        options = self._automoc_options(
            QT6_AUTOSCAN=0,
            QT6_GOBBLECOMMENTS=1,
            QT6_DEBUG=0,
            QT6_AUTOMOC_SCANCPPPATH=1,
        )

        self.assertFalse(options['auto_scan'])
        self.assertTrue(options['gobble_comments'])
        self.assertFalse(options['debug'])
        self.assertTrue(options['auto_cpppath'])

    def test_enable_modules_adds_defines_and_removes_qtdbus(self):
        env = _ModuleEnvironment()
        modules = ['QtCore', 'QtConcurrent', 'QtDBus']

        with patch.object(qt6.sys, 'platform', 'linux'):
            qt6.enable_modules(env, modules)

        self.assertEqual(
            env['CPPDEFINES'],
            ['QT_CORE_LIB', 'QT_CONCURRENT_LIB', 'QT_DBUS_LIB'],
        )
        self.assertEqual(modules, ['QtCore', 'QtConcurrent'])

    def test_enable_modules_uses_qt_testlib_define(self):
        env = _ModuleEnvironment()

        with patch.object(qt6.sys, 'platform', 'linux'):
            qt6.enable_modules(env, ['QtTest'])

        self.assertEqual(env['CPPDEFINES'], ['QT_TESTLIB_LIB'])

    def test_enable_modules_accepts_qt6_only_module(self):
        env = _ModuleEnvironment()

        with patch.object(qt6.sys, 'platform', 'linux'):
            qt6.enable_modules(env, ['QtOpenGLWidgets'])

        self.assertEqual(env['CPPDEFINES'], ['QT_OPENGLWIDGETS_LIB'])

    def test_enable_modules_rejects_removed_qt5_module(self):
        env = _ModuleEnvironment()

        with self.assertRaisesRegex(Exception, 'not Qt6 modules'):
            qt6.enable_modules(env, ['QtScript'])

    def test_enable_modules_tolerates_absent_qtdbus(self):
        env = _ModuleEnvironment()
        modules = ['QtCore', 'QtConcurrent']

        with patch.object(qt6.sys, 'platform', 'linux'):
            qt6.enable_modules(env, modules)

        self.assertEqual(modules, ['QtCore', 'QtConcurrent'])

    def test_appendunique_errors_propagate(self):
        env = _ModuleEnvironment(fail_on_defines=True)

        with patch.object(qt6.sys, 'platform', 'linux'):
            with self.assertRaisesRegex(RuntimeError, 'AppendUnique failed'):
                qt6.enable_modules(env, ['QtCore'])


if __name__ == '__main__':
    unittest.main()
