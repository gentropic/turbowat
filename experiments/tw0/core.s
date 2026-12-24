# Trusted TW0, flat 386. ESI = bytecode, EDI = data, ESP = stack.
# EBX points at the table (core + 2). Direction flag clear.
.intel_syntax noprefix
.code32
.arch i386
.text
core:
    jmp dispatch
table:
    .byte stop-table, literal-table, get-table, put-table
    .byte load-table, byte_load-table, store-table, byte_store-table
    .byte plus-table, minus-table, times-table, band-table, bor-table, bxor-table
    .byte shift-table, zero-table, less-table, greater-table
    .byte branch-table, bz-table, invoke-table, enter_frame-table, return_frame-table
.ifdef console
    .byte input-table, output-table, execute-table
.endif
stop:
.ifdef console
    pop edi
    pop esi
    test esi,esi
    jz finished
    push ecx
    jmp dispatch
finished:
.endif
    hlt                         # result in ECX
literal:
    push ecx
    lodsd
    jmp push_value
get:
    xchg eax,ecx
read_slot:
    push DWORD PTR [ebp+eax*4]
    jmp dispatch
put:
    pop DWORD PTR [ebp+ecx*4]
    jmp dispatch
load:
    push DWORD PTR [edi+ecx]
    jmp dispatch
byte_load:
    movzx eax,BYTE PTR [edi+ecx]
    jmp push_value
store:
    pop eax
    mov [edi+eax],ecx
    jmp dispatch
byte_store:
    pop eax
    mov [edi+eax],cl
    jmp dispatch

.macro binary name, ins
\name:
    \ins DWORD PTR [esp],ecx
    jmp dispatch
.endm
binary plus, add
binary minus, sub
binary band, and
binary bor, or
binary bxor, xor
shift:
    sar DWORD PTR [esp],cl
    jmp dispatch
.ifndef tiny
compact:
    sub eax,55
    cmp eax,73
    jl push_value
    sub eax,137
    jmp read_slot
.endif
times:
    pop eax
    imul eax,ecx
push_value:
    push eax
dispatch:
.ifdef stats
    inc DWORD PTR [edi-4]
    cmp esp,[edi-8]
    jae 1f
    mov [edi-8],esp
1:
.endif
    xor eax,eax
    lodsb
.ifndef tiny
    cmp al,stop-table
    jae compact
.endif
    xlat
    add eax,ebx
    pop ecx                     # common first operand for table operations
    jmp eax

.ifdef console
input:
    push ecx
    in eax,0
    jmp push_value
output:
    xchg eax,ecx
    out 0,al
    jmp push_value
execute:
    # (code offset, data offset, bytes to clear, argument) -> result
    pop eax
    pop edx
    xchg eax,ecx
    xchg esi,[esp]
    add esi,edi
    push edi
    push eax
    add edi,edx
    push edi
    xor eax,eax
    rep stosb
    pop edi
    jmp dispatch
.endif
zero:
    neg ecx
    sbb eax,eax
    inc eax
    jmp push_value
greater:
    pop eax
    cmp ecx,eax
    jmp boolean
less:
    pop eax
    cmp eax,ecx
boolean:
    setl al
    movzx eax,al
    jmp push_value
# Short links change only the displacement width, never the word size.
.macro displacement
.ifdef dense
    lodsw
    cwde
.else
    lodsd
.endif
.endm
bz:
    displacement
    jecxz taken
    jmp dispatch
invoke:
    push ecx
    displacement
    push esi
    jmp taken
branch:
    push ecx
    displacement
taken:
    add esi,eax
    jmp dispatch
enter_frame:
    push ebp
    mov ebp,esp
    jecxz dispatch
again:
    push 0
    loop again
    jmp dispatch
return_frame:
    pop eax
    leave
    pop esi
    lea esp,[esp+ecx*4]
    jmp push_value
