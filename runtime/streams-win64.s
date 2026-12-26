.intel_syntax noprefix
.text
# WIN's stream image starts here at RVA 8192. The kernel and shell
# import address table starts at RVA 4096+64. All references are relative.
start:
.set iat,start-4096+64
.macro api slot
    call qword ptr [rip+iat+8*\slot]
.endm
    sub rsp,56
    xor ecx,ecx
    mov edx,262208                 # state, guest pages, WCHAR scratch
    mov r8d,0x3000
    mov r9d,4                      # PAGE_READWRITE
    api 1                          # VirtualAlloc
    test rax,rax
    jz startup_failed
    lea rsi,[rax+64]
    api 0                          # GetCommandLineW
    mov rcx,rax
    lea rdx,[rsi-20]
    api 17                         # CommandLineToArgvW
    test rax,rax
    jz startup_failed
    add rax,8
    mov [rsi-16],rax               # first argument after program name
    dec dword ptr [rsi-20]
    call enter
    mov ecx,eax
    shr rax,32
    jz exit
    mov ecx,253
    jmp exit
startup_failed:
    mov ecx,71
exit:
    api 4                          # ExitProcess releases argv and pages

enter:
    push rbp
    mov r11,rsp                    # guest trap unwind point
    push 0
    call guest_run
    pop rbp
    ret

# The emitted guest passes (out,input) on the stack. Save the guest
# registers across Win64 calls. RSP must be aligned at every API call.
.macro service name
host_\name:
    push rbp
    mov rbp,rsp
    and rsp,-16
    sub rsp,96
    mov [rsp+64],r11
    mov [rsp+72],r10
    mov eax,[rbp+16]
    lea rdi,[rsi+rax]
.endm
.macro buffer
    mov eax,[rdi]
    mov r13d,[rdi+4]
    mov edx,65536
    sub edx,eax
    jc invalid
    cmp r13d,edx
    ja invalid
    lea r12,[rsi+rax+65536]
.endm

service more
    xor eax,eax
    cmp dword ptr [rsi-20],0
    setg al
    jmp finish

service arg
    buffer
    cmp dword ptr [rsi-20],0
    jle failed
    mov r8,[rsi-16]
    mov r8,[r8]
    xor r9d,r9d
arg_length:
    cmp word ptr [r8+r9*2],0
    je convert_arg
    inc r9d
    jmp arg_length
convert_arg:
    xor eax,eax
    test r9d,r9d
    jz consume
    test r13d,r13d
    jz oversized
    mov ecx,65001
    mov edx,0x80                   # WC_ERR_INVALID_CHARS
    mov [rsp+32],r12
    mov [rsp+40],r13
    mov qword ptr [rsp+48],0
    mov qword ptr [rsp+56],0
    api 9                          # WideCharToMultiByte, no trailing NUL
    test eax,eax
    jnz consume
    api 6
    cmp eax,122
    je oversized
    jmp invalid
consume:
    add qword ptr [rsi-16],8
    dec dword ptr [rsi-20]
    jmp finish

# Decode the current UTF-8 span into the private scratch area.
.macro decode
    mov ecx,65001
    mov edx,8                      # MB_ERR_INVALID_CHARS
    mov r8,r12
    mov r9d,r13d
    lea rax,[rsi+131072]
    mov [rsp+32],rax
    mov qword ptr [rsp+40],65536
    api 10                         # MultiByteToWideChar
.endm

# Store full HANDLEs outside guest memory. Grow before opening files.
service open
    xor eax,eax
    .byte 0xe9                     # fixed near branch, also for pruned images
    .long open_path-.-4
service create
    mov eax,[rdi+8]
    cmp eax,1
    ja invalid
    inc eax
open_path:
    mov [rsp+88],eax
    buffer
    cmp r13d,edx
    jae invalid
    cmp byte ptr [r12+r13],0
    jne invalid
    mov r14d,[rsi-36]
    mov rdx,[rsi-32]
scan_slot:
    cmp r14d,[rsi-40]
    jae grow_slots
    cmp qword ptr [rdx+r14*8],0
    je slot_ready
    inc r14d
    jmp scan_slot
grow_slots:
    test r14d,r14d
    js failed
    api 13                         # GetProcessHeap
    mov rcx,rax
    mov edx,8                      # HEAP_ZERO_MEMORY
    test r14d,r14d
    jnz resize_slots
    mov r8d,128
    api 14                         # HeapAlloc
    mov ecx,16
    jmp install_slots
resize_slots:
    mov r8,[rsi-32]
    mov r9,r14
    shl r9,4
    api 15                         # HeapReAlloc
    lea ecx,[r14+r14]
install_slots:
    test rax,rax
    jz failed
    mov [rsi-32],rax
    mov [rsi-40],ecx
slot_ready:
    decode
    test eax,eax
    jz failed
    lea rcx,[rsi+131072]
    mov word ptr [rcx+rax*2],0
    mov eax,[rsp+88]
    mov edx,0x80000000             # GENERIC_READ
    mov r8d,3                      # OPEN_EXISTING
    test eax,eax
    jz save_access
    mov edx,0x40000000             # GENERIC_WRITE
    mov r8d,2                      # CREATE_ALWAYS
    dec eax
    jz save_access
    mov edx,4                      # FILE_APPEND_DATA
    mov r8d,4                      # OPEN_ALWAYS
save_access:
    mov [rsp+32],r8
    mov r8d,7
    xor r9d,r9d
    mov qword ptr [rsp+40],128
    mov qword ptr [rsp+48],0
    api 5                          # CreateFileW
    cmp rax,-1
    je failed
    mov rdx,[rsi-32]
    mov [rdx+r14*8],rax
    mov eax,r14d
    inc r14d
    mov [rsi-36],r14d
    jmp finish

.macro file_slot
    cmp ecx,[rsi-40]
    jae failed
    mov rdx,[rsi-32]
    lea rdx,[rdx+rcx*8]
    mov rcx,[rdx]
    test rcx,rcx
    jz failed
.endm
service close
    mov ecx,[rdi]
    file_slot
    xor eax,eax
    mov [rdx],rax
    mov eax,[rdi]
    cmp eax,[rsi-36]
    cmovae eax,[rsi-36]
    mov [rsi-36],eax
    api 8                          # CloseHandle
    test eax,eax
    jz failed
    xor eax,eax
    jmp finish

service readFile
    buffer
    mov ecx,[rdi+8]
    file_slot
    jmp read_bytes
service read
    buffer
    mov ecx,-10
    api 2                          # GetStdHandle(STD_INPUT_HANDLE)
    mov rcx,rax
read_bytes:
    mov rdx,r12
    mov r8d,r13d
    lea r9,[rsp+80]
    mov qword ptr [rsp+32],0
    api 7                          # ReadFile
    test eax,eax
    jnz transferred
    api 6                          # GetLastError
    cmp eax,109                    # ERROR_BROKEN_PIPE
    je eof
    cmp eax,38                     # ERROR_HANDLE_EOF
    jne failed
eof:
    xor eax,eax
    jmp finish

service putFile
    buffer
    mov ecx,[rdi+8]
    file_slot
    mov r14,rcx
    jmp raw_output
service write
    buffer
    mov ecx,-11
    jmp output
service error
    buffer
    mov ecx,-12
output:
    api 2
    mov r14,rax
    mov rcx,rax
    lea rdx,[rsp+80]
    api 11                         # GetConsoleMode
    test eax,eax
    jz raw_output
    decode
    test eax,eax
    jz raw_output                  # non-UTF-8 data
    mov edi,eax
    lea r12,[rsi+131072]
console_loop:
    mov rcx,r14
    mov rdx,r12
    mov r8d,edi
    lea r9,[rsp+80]
    mov qword ptr [rsp+32],0
    api 12                         # WriteConsoleW
    test eax,eax
    jz failed
    mov eax,[rsp+80]
    test eax,eax
    jz failed
    lea r12,[r12+rax*2]
    sub edi,eax
    jnz console_loop
    mov eax,r13d                   # return bytes consumed, not WCHARs
    jmp finish
raw_output:
    mov rcx,r14
    mov rdx,r12
    mov r8d,r13d
    lea r9,[rsp+80]
    mov qword ptr [rsp+32],0
    api 3                          # WriteFile, including NUL and LF
    test eax,eax
    jz failed
transferred:
    mov eax,[rsp+80]
    jmp finish
invalid:
    mov eax,-3
    jmp finish
oversized:
    mov eax,-2
    jmp finish
failed:
    mov eax,-1
finish:
    mov ecx,[rbp+24]
    mov [rsi+rcx],eax
    mov r11,[rsp+64]
    mov r10,[rsp+72]
    xor eax,eax
    leave
    ret 16
