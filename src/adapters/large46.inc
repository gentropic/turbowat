# E46. R12 = seekable descriptor, R13 = byte count.
# AWP can measure a seekable input without copying it. Leave the
# position unchanged if stdin was already partway through the file.
.set limit,0x7fb00000
    .ifndef objects
    xor r12d,r12d
    xor edi,edi
    xor esi,esi
    mov edx,1                       # SEEK_CUR
    mov eax,8
    syscall
    test rax,rax
    js spool
    mov r14,rax
    mov edx,2                       # SEEK_END
    mov eax,8
    syscall
    test rax,rax
    js io_error
    sub rax,r14
    cmp rax,limit
    ja too_large
    mov r13,rax
    mov rsi,r14
    xor edx,edx                     # SEEK_SET
    mov eax,8
    syscall
    cmp rax,r14
    jne io_error
    jmp measured
    .endif
spool:
    # AWL and non-seekable AWP inputs. No pathname survives exit.
    mov eax,2
    lea rdi,[rip+scratch_dir]
    mov esi,0x410002               # O_TMPFILE | O_RDWR
    mov edx,384                    # 0600
    syscall
    test eax,eax
    js io_error
    mov r12d,eax
    xor r13d,r13d
    .ifndef objects
    # AWP also accepts pipes. Measure the raw stream before writing ELF.
collect:
    xor edi,edi
    call read_block
    test eax,eax
    jz measured
    mov edx,eax
    call append
    jmp collect
measured:
    .endif
    mov esi,ram
    mov dword ptr [rsi],input-ram
    mov dword ptr [rsi+4],65536
    mov dword ptr [rsi+8],limit
    mov edi,r13d
    call image
    mov edi,253
    mov edx,eax
    shr rax,32
    jnz exit
    test edx,edx
    js failed
    .ifdef objects
    cmp edx,r13d
    jne io_error
    .else
    cmp edx,552
    jne io_error
    mov edi,1
    mov esi,output
    call write_all
    .endif
    .ifndef objects
    test r12d,r12d
    jz copy
    .endif
    mov eax,8                      # lseek(spool,0,SEEK_SET)
    mov edi,r12d
    xor esi,esi
    xor edx,edx
    syscall
    test rax,rax
    jnz io_error
copy:
    test r13d,r13d
    jz complete
    mov edi,r12d
    call read_block
    test eax,eax
    jz io_error
    sub r13d,eax
    jc io_error
    mov edi,1
    mov edx,eax
    call write_all
    jmp copy
complete:
    xor edi,edi
    jmp exit

read_block:
    mov esi,output
    mov edx,65536
retry_read:
    xor eax,eax
    syscall
    cmp eax,-4
    je retry_read
    test eax,eax
    js io_error
    ret

    .ifdef objects
append_block:
    mov edx,[ram+1268]
    cmp edx,65536
    ja io_error
    call append
    xor eax,eax
    jmp return_value

patch_word:
    mov r10d,[ram+1272]
    lea rax,[r10+4]
    cmp rax,r13
    ja io_error
    mov edi,r12d
    mov esi,ram+1276
    mov edx,4
retry_patch:
    mov eax,18                     # pwrite64 preserves append position
    syscall
    cmp eax,-4
    je retry_patch
    cmp eax,4
    jne io_error
    xor eax,eax
    jmp return_value
    .endif

append:
    add r13d,edx
    cmp r13d,limit
    ja too_large
    mov edi,r12d
    mov esi,output
write_all:
    mov eax,1
    syscall
    cmp eax,-4
    je write_all
    test eax,eax
    jle io_error
    add esi,eax
    sub edx,eax
    jnz write_all
    ret
too_large:
    mov edi,2
    jmp exit
scratch_dir:
    .asciz "/tmp"
