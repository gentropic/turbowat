@echo off
TWC <MODULE.TW >TMP.WAS
if errorlevel 1 goto fail
TWE <TMP.WAS >TMP.BIN
if errorlevel 1 goto fail
TWP <TMP.BIN >NEWC.EXE
if errorlevel 1 goto fail
if exist TICK.COM TICK NEWC
TWC <EMIT86.TW >TMP.WAS
if errorlevel 1 goto fail
TWE <TMP.WAS >TMP.BIN
if errorlevel 1 goto fail
TWP <TMP.BIN >NEWE.EXE
if errorlevel 1 goto fail
if exist TICK.COM TICK NEWE
TWC <PACK86.TW >TMP.WAS
if errorlevel 1 goto fail
TWE <TMP.WAS >TMP.BIN
if errorlevel 1 goto fail
TWP <TMP.BIN >NEWP.EXE
if errorlevel 1 goto fail
if exist TICK.COM TICK NEWP
NEWP <TMP.BIN >AGAIN.EXE
if errorlevel 1 goto fail
NEWC <CALLS.TW >CALLS.WAS
if errorlevel 1 goto fail
NEWE <CALLS.WAS >CALLS.BIN
if errorlevel 1 goto fail
copy /b STUB.BIN+CALLS.BIN CALLS.COM
if errorlevel 1 goto fail
CALLS.COM
if errorlevel 133 goto fail
if not errorlevel 132 goto fail
echo OK>OK.TXT
goto done
:fail
echo FAILED
:done
