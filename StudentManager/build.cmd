@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "FX=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319"
if not exist "%FX%\csc.exe" set "FX=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319"
if not exist "%FX%\WPF\PresentationFramework.dll" (
    echo The .NET Framework 4.8 desktop runtime and compiler are required.
    popd
    exit /b 1
)
if not exist "bin\" mkdir "bin"
set "CSC=%FX%\csc.exe"
set "FLAGS=/nologo /codepage:65001 /warn:4 /optimize+ /platform:anycpu /r:System.Runtime.Serialization.dll /r:Microsoft.VisualBasic.dll"
if /I "%~1"=="test" goto test
set "TARGET=/target:winexe /out:bin\StudentManager.exe"
if /I "%~1"=="test-ui" (
    if not exist "obj\" mkdir "obj"
    set "TARGET=/target:exe /main:StudentGestures /out:obj\StudentGestures.exe tests\StudentGestures.cs"
)
"%CSC%" %FLAGS% %TARGET% ^
 /r:System.Windows.Forms.dll /r:System.Drawing.dll ^
 /lib:"%FX%\WPF" /r:WindowsBase.dll /r:PresentationCore.dll /r:PresentationFramework.dll /r:System.Xaml.dll ^
 /resource:src\Theme.xaml,Theme.xaml /resource:src\Main.xaml,Main.xaml ^
 /resource:src\Editor.xaml,Editor.xaml /resource:src\Transfer.xaml,Transfer.xaml ^
 /resource:src\Confirm.xaml,Confirm.xaml src\*.cs
if errorlevel 1 goto failed
if /I "%~1"=="test-ui" goto gestures
echo Built %CD%\bin\StudentManager.exe
popd
exit /b 0

:gestures
"obj\StudentGestures.exe" "%CD%\sample.csv"
if errorlevel 1 goto failed
popd
exit /b 0

:test
if not exist "obj\" mkdir "obj"
"%CSC%" %FLAGS% /target:exe /out:obj\DomainTests.exe src\Domain.cs src\Storage.cs tests\DomainTests.cs
if errorlevel 1 goto failed
"obj\DomainTests.exe"
if errorlevel 1 goto failed
popd
exit /b 0

:failed
popd
exit /b 1
