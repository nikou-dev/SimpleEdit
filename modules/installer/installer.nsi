; Built by build.py. Installs for the current user only, so it needs no admin rights.
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SimpleEdit"
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${__FILEDIR__}\side.bmp"

Name "SimpleEdit"
OutFile "${OUTPUT}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "SimpleEdit"
VIAddVersionKey "FileDescription" "SimpleEdit Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define MUI_WELCOMEPAGE_TITLE "Install SimpleEdit"
!define MUI_WELCOMEPAGE_TEXT "This adds $\"Edit in SimpleEdit$\" to the menu you get when you right-click a video.$\r$\n$\r$\nClick Install to continue."
!define MUI_FINISHPAGE_TITLE "SimpleEdit is installed"
!define MUI_FINISHPAGE_TEXT "Right-click a video and choose $\"Edit in SimpleEdit$\"."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; A fixed folder, because it is deleted as a whole when updating and uninstalling.
Function .onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\SimpleEdit"
FunctionEnd

Function un.onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\SimpleEdit"
FunctionEnd

!macro WAIT_UNTIL_CLOSED un
Function ${un}WaitUntilClosed
  retry:
  IfFileExists "$INSTDIR\SimpleEdit.exe" 0 done
  ClearErrors
  FileOpen $0 "$INSTDIR\SimpleEdit.exe" a ; fails while it is running
  IfErrors 0 closed
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "SimpleEdit is open. Close it and click Retry." /SD IDCANCEL IDRETRY retry
  SetErrorLevel 1
  Quit
  closed:
  FileClose $0
  done:
FunctionEnd
!macroend
!insertmacro WAIT_UNTIL_CLOSED ""
!insertmacro WAIT_UNTIL_CLOSED "un."

Section
  Call WaitUntilClosed
  IfFileExists "$INSTDIR\SimpleEdit.exe" 0 +3
  ExecWait '"$INSTDIR\SimpleEdit.exe" --unregister'
  RMDir /r "$INSTDIR"

  SetOutPath "$INSTDIR"
  File /r "${APP}\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "SimpleEdit"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\SimpleEdit.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" $0

  DetailPrint "Adding the right-click entry..."
  ExecWait '"$INSTDIR\SimpleEdit.exe" --register' $0
  StrCmp $0 0 +2
  MessageBox MB_OK|MB_ICONINFORMATION "$\"Edit in SimpleEdit$\" is under $\"Show more options$\" when you right-click a video.$\r$\n$\r$\nTo have it in the main menu, use Windows 11, turn on Developer Mode in Windows Settings, and run this installer again." /SD IDOK
SectionEnd

Section "Uninstall"
  Call un.WaitUntilClosed
  DetailPrint "Removing the right-click entry..."
  ExecWait '"$INSTDIR\SimpleEdit.exe" --unregister' $0
  StrCmp $0 0 +2
  MessageBox MB_OK|MB_ICONEXCLAMATION "Windows could not remove the right-click entry completely." /SD IDOK
  SetOutPath "$TEMP"
  RMDir /r "$INSTDIR"
  RMDir /r "$LOCALAPPDATA\SimpleEdit" ; the saved settings
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
