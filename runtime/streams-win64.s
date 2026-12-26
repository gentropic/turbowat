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
    api 31                         # CommandLineToArgvW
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
    jne opened
    # CREATE_ALWAYS can deny truncation on an existing hidden file.
    cmp dword ptr [rsp+32],2
    jne failed
    api 6
    cmp eax,5
    jne failed
    lea rcx,[rsi+131072]
    mov edx,0x40000000
    mov r8d,7
    xor r9d,r9d
    mov qword ptr [rsp+32],5
    api 5
    cmp rax,-1
    je failed
opened:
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

# platform.fs. Keep the original raw address and process state distinct.
service fs
    push rbx
    sub rsp,696
    lea rbx,[rsi+65536]
    lea r12,[rsi+131072]
    lea r13,[rip+iat]
    mov eax,[rdi]
    test eax,eax
    jz fs_style
    cmp eax,17
    jne fs_dispatch
    cmp dword ptr [rdi+4],2
    ja fs_bad
    mov ecx,-10
    sub ecx,[rdi+4]
    call [r13+16]
    mov rcx,rax
    jmp fs_info
fs_dispatch:
    cmp eax,2
    je fs_token
    cmp eax,5
    je fs_token
    cmp eax,16
    je fs_token
    cmp eax,11
    je fs_token
    cmp eax,12
    je fs_token
    mov r9d,[rdi+4]
    test r9d,r9d
    jle fs_invalid
    cmp r9d,65535
    ja fs_invalid
    cmp byte ptr [rbx+r9],0
    jne fs_invalid
    # Decode adjacent paths together for rename, keeping the separator.
    cmp eax,6
    jne fs_decode
    mov ecx,[rdi+8]
    test ecx,ecx
    jle fs_invalid
    cmp ecx,65535
    ja fs_invalid
    lea r9d,[r9+rcx+1]
    cmp r9d,65535
    ja fs_invalid
    cmp byte ptr [rbx+r9],0
    jne fs_invalid
fs_decode:
    inc r9d
    mov ecx,65001
    mov edx,8
    mov r8,rbx
    mov [rsp+32],r12
    mov qword ptr [rsp+40],65536
    call [r13+80]
    test eax,eax
    jz fs_error
    mov [rsp+664],eax
    mov eax,[rdi]
    mov rcx,r12
    xor edx,edx
    cmp eax,1
    je fs_stat
    cmp eax,14
    je fs_stat
    cmp eax,6
    je fs_move
    cmp eax,7
    je fs_delete
    cmp eax,8
    je fs_make
    cmp eax,9
    je fs_remove
    # Reserve a free file slot before modifying the directory.
    mov r14d,[rsi-36]
    mov rdx,[rsi-32]
fs_scan:
    cmp r14d,[rsi-40]
    jae fs_grow
    cmp qword ptr [rdx+r14*8],0
    je fs_ready
    inc r14d
    jmp fs_scan
fs_grow:
    test r14d,r14d
    js fs_memory
    call [r13+104]
    mov rcx,rax
    mov edx,8
    test r14d,r14d
    jnz fs_resize
    mov r8d,128
    call [r13+112]
    mov ecx,16
    jmp fs_install
fs_resize:
    mov r8,[rsi-32]
    mov r9,r14
    shl r9,4
    call [r13+120]
    lea ecx,[r14+r14]
fs_install:
    test rax,rax
    jz fs_memory
    mov [rsi-32],rax
    mov [rsi-40],ecx
fs_ready:
    cmp dword ptr [rdi],10
    je fs_first
    cmp dword ptr [rdi],13
    jne fs_write
    mov edx,0x80000000
    mov eax,3
    jmp fs_open
fs_write:
    cmp dword ptr [rdi],15
    je fs_private
    mov edx,0x40000000
    mov eax,1
    cmp dword ptr [rdi],3
    je fs_open
    cmp dword ptr [rdi],4
    jne fs_invalid
    mov eax,4
    jmp fs_open
fs_stat:
    mov eax,3
fs_open:
    mov rcx,r12
    mov r8d,7
    xor r9d,r9d
    mov [rsp+32],rax
    mov qword ptr [rsp+40],0x02000000
    mov qword ptr [rsp+48],0
    cmp dword ptr [rdi],14
    jne fs_create
    or dword ptr [rsp+40],0x00200000  # FILE_FLAG_OPEN_REPARSE_POINT
    jmp fs_create
fs_private:
    # SECURITY_ATTRIBUTES at +64. Self-relative protected DACL at +88
    # with one allow ACE for OWNER RIGHTS (S-1-3-4), no inheritance.
    lea r9,[rsp+64]
    mov qword ptr [r9],24
    lea rax,[r9+24]
    mov [r9+8],rax
    mov qword ptr [r9+16],0
    mov dword ptr [rax],0x90040001
    mov qword ptr [rax+4],0
    mov dword ptr [rax+12],0
    mov dword ptr [rax+16],20
    mov dword ptr [rax+20],0x001c0002
    mov dword ptr [rax+24],1
    mov dword ptr [rax+28],0x00140000
    mov dword ptr [rax+32],0x001f01ff
    mov dword ptr [rax+36],0x101
    mov dword ptr [rax+40],0x03000000
    mov dword ptr [rax+44],4
    mov rcx,r12
    mov edx,0xc0000000
    xor r8d,r8d
    mov qword ptr [rsp+32],1
    mov qword ptr [rsp+40],128
    mov qword ptr [rsp+48],0
fs_create:
    call [r13+40]
    cmp rax,-1
    je fs_error
    mov rcx,rax
    cmp dword ptr [rdi],1
    je fs_info
    cmp dword ptr [rdi],14
    je fs_info
    cmp dword ptr [rdi],15
    jne fs_save
    # Fail before returning a writable token on filesystems without ACLs.
    mov [rsp+672],rax
    xor edx,edx
    xor r8d,r8d
    xor r9d,r9d
    mov qword ptr [rsp+32],0
    lea rax,[rsp+64]
    mov [rsp+40],rax
    mov qword ptr [rsp+48],0
    mov qword ptr [rsp+56],0
    call [r13+224]
    mov rcx,[rsp+672]
    test eax,eax
    jz fs_unprotected
    mov rax,rcx
    test dword ptr [rsp+64],8
    jnz fs_save
fs_unprotected:
    call [r13+64]
    mov rcx,r12
    call [r13+144]
    mov eax,-50
    jmp fs_done
fs_save:
    mov rdx,[rsi-32]
    mov [rdx+r14*8],rax
    mov eax,r14d
    inc r14d
    mov [rsi-36],r14d
    jmp fs_done
fs_move:
    mov rdx,r12
fs_find:
    add rdx,2
    cmp word ptr [rdx-2],0
    jne fs_find
    mov r8d,1
    call [r13+136]
    jmp fs_check
fs_delete:
    call [r13+144]
    jmp fs_check
fs_make:
    call [r13+160]
    jmp fs_check
fs_remove:
    call [r13+168]
    jmp fs_check
fs_token:
    mov r14d,[rdi+4]
    cmp r14d,[rsi-40]
    jae fs_bad
    mov rdx,[rsi-32]
    lea rdx,[rdx+r14*8]
    mov rcx,[rdx]
    test rcx,rcx
    jz fs_bad
    cmp eax,2
    je fs_info
    cmp eax,11
    je fs_next
    cmp eax,12
    je fs_close
    mov r14,rcx
    cmp eax,16
    jne fs_seek
    call [r13+216]
    test eax,eax
    jz fs_error
    mov rcx,r14
fs_seek:
    xor edx,edx
    xor r8d,r8d
    xor r9d,r9d
    call [r13+208]
    test eax,eax
    jz fs_error
    cmp dword ptr [rdi],16
    je fs_ok
    mov rcx,r14
    call [r13+152]
    jmp fs_check
fs_info:
    mov r14,rcx
    call [r13+232]
    cmp eax,2
    je fs_device
    cmp eax,3
    jne fs_disk
fs_device:
    # A character device or pipe has no regular-file identity.
    push rdi
    mov rdi,rbx
    xor eax,eax
    mov ecx,17
    rep stosd
    pop rdi
    mov dword ptr [rbx],3
    jmp fs_info_done
fs_disk:
    mov rcx,r14
    lea rdx,[rsp+64]
    call [r13+128]
    test eax,eax
    jz fs_info_error
    # Use the 128-bit identity where available, including on ReFS.
    mov rcx,r14
    mov edx,18
    lea r8,[rbx+32]
    mov r9d,24
    call [r13+200]
    test eax,eax
    jnz fs_details
    # Only fall back to the legacy ID for unsupported queries.
    call [r13+48]
    cmp eax,87
    je fs_legacy
    cmp eax,50
    je fs_legacy
    cmp eax,1
    je fs_legacy
    neg eax
    jmp fs_info_done
fs_legacy:
    mov eax,[rsp+92]
    mov [rbx+32],rax
    mov eax,[rsp+112]
    mov [rbx+40],eax
    mov eax,[rsp+108]
    mov [rbx+44],eax
    mov qword ptr [rbx+48],0
fs_details:
    mov eax,[rsp+64]
    mov [rbx+4],eax
    and eax,16
    shr eax,4
    inc eax
    cmp dword ptr [rdi],14
    jne fs_kind
    test dword ptr [rsp+64],1024
    jz fs_kind
    mov eax,4
fs_kind:
    mov [rbx],eax
    mov eax,[rsp+100]
    mov [rbx+8],eax
    mov eax,[rsp+96]
    mov [rbx+12],eax
    mov rax,[rsp+84]
    lea rcx,[rbx+16]
    call fs_time
    mov rax,[rsp+76]
    lea rcx,[rbx+56]
    call fs_time
    xor eax,eax
    jmp fs_info_done
fs_info_error:
    call [r13+48]
    neg eax
fs_info_done:
    cmp dword ptr [rdi],17
    je fs_done
    cmp dword ptr [rdi],2
    je fs_done
    mov ebx,eax
    mov rcx,r14
    call [r13+64]
    mov eax,ebx
    jmp fs_done
fs_time:
    # FILETIME uses 100 ns ticks since 1601, including pre-epoch dates.
    xor edx,edx
    mov r8d,10000000
    div r8
    mov r8,11644473600
    sub rax,r8
    mov [rcx],rax
    imul edx,edx,100
    mov [rcx+8],edx
    ret
fs_first:
    mov eax,[rsp+664]
    cmp eax,65534
    ja fs_invalid
    lea rcx,[r12+rax*2-2]
    cmp word ptr [rcx-2],47
    je fs_star
    cmp word ptr [rcx-2],92
    je fs_star
    mov word ptr [rcx],92
    add rcx,2
fs_star:
    mov dword ptr [rcx],42
    mov rcx,r12
    lea rdx,[rsp+64]
    call [r13+176]
    cmp rax,-1
    je fs_error
    mov [rsp+672],rax
    jmp fs_name
fs_next:
    lea rdx,[rsp+64]
    call [r13+184]
    test eax,eax
    jnz fs_name
    call [r13+48]
    cmp eax,18
    je fs_ok
    neg eax
    jmp fs_done
fs_name:
    mov ecx,65001
    mov edx,128
    lea r8,[rsp+108]
    mov r9d,-1
    lea rax,[rbx+4]
    mov [rsp+32],rax
    mov qword ptr [rsp+40],65532
    mov qword ptr [rsp+48],0
    mov qword ptr [rsp+56],0
    call [r13+72]
    test eax,eax
    jz fs_decode_error
    dec eax
    cmp dword ptr [rdi],11
    je fs_done
    mov [rbx],eax
    mov rax,[rsp+672]
    jmp fs_save
fs_decode_error:
    cmp dword ptr [rdi],11
    je fs_error
    mov dword ptr [rbx],-1113
    mov rax,[rsp+672]
    jmp fs_save
fs_close:
    mov qword ptr [rdx],0
    cmp r14d,[rsi-36]
    jae fs_retire
    mov [rsi-36],r14d
fs_retire:
    call [r13+192]
fs_check:
    test eax,eax
    jz fs_error
fs_ok:
    xor eax,eax
    jmp fs_done
fs_bad:
    mov eax,-6
    jmp fs_done
fs_memory:
    mov eax,-8
    jmp fs_done
fs_error:
    call [r13+48]
    neg eax
    jmp fs_done
fs_invalid:
    mov eax,-87
    jmp fs_done
fs_style:
    mov eax,1
fs_done:
    add rsp,696
    pop rbx
    .byte 0xe9
    .long finish-.-4
