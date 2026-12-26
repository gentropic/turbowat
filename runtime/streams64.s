.intel_syntax noprefix
.text
.global _start
_start:
    lea r15,[rsp+16]              # argv[1]
    xor r13d,r13d
    # Keep the inherited SIGPIPE disposition for Unix pipelines.
    lea rsi,[rip+pages]
    call enter
    mov edi,eax
    shr rax,32
    jz exit
trapped:
    mov edi,253
exit:
    mov eax,60
    syscall
enter:
    push rbp
    mov r11,rsp
    push 0
    call guest_run
    pop rbp
    ret

host_more:
    xor eax,eax
    cmp qword ptr [r15],0
    setne al
    jmp finish
host_close:
    mov ecx,[rsp+8]
    mov edi,[rsi+rcx]
    mov eax,3
    push r11
    syscall                       # Never retry close after EINTR.
    pop r11
    jmp finish
host_open:
    mov edi,4
    jmp transfer
host_readFile:
    mov edi,5
    jmp transfer
host_create:
    mov edi,6
    jmp transfer
host_putFile:
    mov edi,7
    jmp transfer
host_read:
    xor edi,edi
    jmp transfer
host_write:
    mov edi,1
    jmp transfer
host_error:
    mov edi,2
    jmp transfer
host_arg:
    mov edi,3
transfer:
    # Input and output records live in the compiler's checked frame.
    mov ecx,[rsp+8]
    mov edx,[rsi+rcx+4]
    mov ecx,[rsi+rcx]
    mov eax,65536
    sub eax,ecx
    jc invalid
    cmp edx,eax
    ja invalid
    cmp edi,3
    je argument
    xor r8d,r8d                   # O_RDONLY
    cmp edi,6
    je open_path
    cmp edi,4
    je open_path
    xor eax,eax
    cmp edi,5
    jb standard
    seta al                       # SYS_write for putFile
    mov edi,[rsp+8]
    mov edi,[rsi+rdi+8]
    jmp buffer
standard:
    test edi,edi
    setne al
buffer:
    push r11
    push rsi
    lea rsi,[rsi+rcx+65536]
    jmp transfer_syscall
open_path:
    cmp edx,eax
    jae invalid
    cmp edi,6
    jne open_flags
    mov edi,[rsp+8]
    mov r8d,[rsi+rdi+8]
    cmp r8d,1
    ja invalid
    shl r8d,9
    add r8d,0x241                 # create and truncate or append
open_flags:
    lea rdi,[rsi+rcx+65536]
    cmp byte ptr [rdi+rdx],0
    jne invalid
    push r11
    push rsi
    mov esi,r8d
    mov edx,438                   # 0666 subject to umask
    mov eax,2
transfer_syscall:
    mov r8d,eax
retry:
    mov eax,r8d
    syscall
    cmp eax,-4
    je retry
    cmp r8d,2
    # Keep the fixed-width branch used by the native image writer.
    {disp32} jne 2f
    # A file must never take over a closed standard stream.
    cmp eax,3
    jae 1f
    mov edi,eax
    mov esi,1030
    mov edx,3
    mov eax,72
    syscall
    push rax
    mov eax,3
    syscall
    pop rax
1:
2:
    pop rsi
    pop r11
    test eax,eax
    jns finish
    jmp failed
argument:
    mov rdi,[r15]
    test rdi,rdi
    jz failed
    xor eax,eax
scan:
    cmp byte ptr [rdi+rax],0
    je copy
    cmp eax,edx
    jae oversized
    inc eax
    jmp scan
copy:
    add r15,8
    push rsi
    lea rdx,[rsi+rcx+65536]
    mov rsi,rdi
    mov rdi,rdx
    mov ecx,eax
    rep movsb
    pop rsi
    jmp finish
oversized:
    mov eax,-2
    jmp finish
invalid:
    mov eax,-3
    jmp finish
failed:
    mov eax,-1
finish:
    mov ecx,[rsp+16]
    mov [rsi+rcx],eax
    xor eax,eax
    ret 16
# Filesystem adapter. The importing unit owns the 64 KiB raw page.
host_fs:
    mov ecx,[rsp+8]
    mov eax,[rsi+rcx]
    mov edx,[rsi+rcx+4]
    mov r8d,[rsi+rcx+8]
    push rsi
    push r11
    push rbx
    push r12
    mov ebx,edx
    lea r12,[rsi+65536]
    test eax,eax
    jz fs_done
    mov edi,ebx
    cmp eax,17
    jne 2f
    cmp edi,2
    ja fs_invalid
    jbe fs_handle
2:
    cmp eax,2
    je fs_handle
    cmp eax,5
    je fs_reset
    cmp eax,16
    je fs_rewind
    cmp eax,11
    je fs_read
    cmp eax,12
    je fs_read
    # Reject paths outside the raw page before invoking the kernel.
    test ebx,ebx
    jle fs_invalid
    cmp ebx,65535
    ja fs_invalid
    cmp byte ptr [r12+rbx],0
    jne fs_invalid
    mov rdi,r12
    cmp eax,1
    je fs_stat
    cmp eax,14
    je fs_lstat
    cmp eax,15
    je fs_private
    cmp eax,6
    je fs_rename
    cmp eax,7
    je fs_unlink
    cmp eax,8
    je fs_mkdir
    cmp eax,9
    je fs_rmdir
    xor esi,esi
    cmp eax,13
    je fs_open
    mov esi,65536
    cmp eax,10
    je fs_open
    mov esi,193
    cmp eax,3
    je fs_open
    cmp eax,4
    jne fs_invalid
    mov esi,65
    jmp fs_open
fs_private:
    mov esi,524482            # O_CLOEXEC | O_CREAT | O_EXCL | O_RDWR
    mov edx,384               # 0600 before umask
    jmp fs_create
fs_open:
    mov edx,438
fs_create:
    mov eax,2
    syscall
    # A file must never take over a closed standard stream.
    cmp eax,3
    jae 1f
    mov edi,eax
    mov esi,1030
    mov edx,3
    mov eax,72
    syscall
    push rax
    mov eax,3
    syscall
    pop rax
1:
    jmp fs_done
fs_rewind:
    mov eax,74                 # fsync completed scratch before changing target
    syscall
    test rax,rax
    js fs_done
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    jmp fs_done
fs_reset:
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    js fs_done
    mov eax,77
    syscall
    jmp fs_done
fs_rename:
    test r8d,r8d
    jle fs_invalid
    mov ecx,65534
    sub ecx,ebx
    jb fs_invalid
    cmp r8d,ecx
    ja fs_invalid
    lea rsi,[r12+rbx+1]
    cmp byte ptr [rsi+r8],0
    jne fs_invalid
    mov eax,82
    syscall
    jmp fs_done
fs_unlink:
    mov eax,87
    syscall
    jmp fs_done
fs_mkdir:
    mov esi,511
    mov eax,83
    syscall
    jmp fs_done
fs_rmdir:
    mov eax,84
    syscall
    jmp fs_done
fs_read:
    # R13 owns a list of open directory buffers, never guest pointers.
    # Each mapping holds next, descriptor, cursor and valid byte count.
    mov rdx,r13
    xor esi,esi
fs_search:
    test rdx,rdx
    jz fs_missing
    cmp edi,[rdx+8]
    je fs_found
    mov rsi,rdx
    mov rdx,[rdx]
    jmp fs_search
fs_found:
    cmp eax,11
    je fs_batch
    mov rcx,[rdx]
    test rsi,rsi
    jz fs_head
    mov [rsi],rcx
    jmp fs_release
fs_head:
    mov r13,rcx
fs_release:
    mov rdi,rdx
    mov esi,8192
    mov eax,11
    syscall
    mov edi,ebx
    jmp fs_close
fs_missing:
    cmp eax,12
    je fs_close
    push r9
    xor edi,edi
    mov esi,8192
    mov edx,3
    mov r10d,34
    mov r8d,-1
    xor r9d,r9d
    mov eax,9
    syscall
    pop r9
    test rax,rax
    js fs_done
    mov [rax],r13
    mov [rax+8],ebx
    mov r13,rax
    mov rdx,rax
    mov edi,ebx
fs_batch:
    mov ecx,[rdx+12]
    cmp ecx,[rdx+16]
    jb fs_record
    mov r8,rdx
    lea rsi,[rdx+24]
    mov edx,4096
fs_refill:
    mov eax,217
    syscall
    cmp eax,-4
    je fs_refill
    test rax,rax
    jle fs_done
    mov rdx,r8
    mov [rdx+16],eax
    xor ecx,ecx
fs_record:
    lea rsi,[rdx+rcx+24]
    movzx eax,word ptr [rsi+16]
    add ecx,eax
    mov [rdx+12],ecx
    add rsi,19
    lea rdi,[r12+4]
    xor eax,eax
fs_name:
    cmp byte ptr [rsi],0
    je fs_done
    movsb
    inc eax
    jmp fs_name
fs_close:
    mov eax,3
    syscall
    jmp fs_done
fs_lstat:
    mov eax,6
    jmp fs_info
fs_stat:
    mov eax,4
    jmp fs_info
fs_handle:
    mov eax,5
fs_info:
    # struct stat is host scratch and never becomes a guest record.
    sub rsp,144
    mov rsi,rsp
    syscall
    test eax,eax
    js fs_pop
    mov edx,[rsp+24]
    mov [r12+4],edx
    and edx,61440
    mov ecx,1
    cmp edx,32768
    je fs_kind
    inc ecx
    cmp edx,16384
    je fs_kind
    inc ecx
    cmp edx,40960
    jne fs_kind
    inc ecx
fs_kind:
    mov [r12],ecx
    mov rcx,[rsp+48]
    mov [r12+8],rcx
    mov rcx,[rsp+88]
    mov [r12+16],rcx
    mov ecx,[rsp+96]
    mov [r12+24],ecx
    mov rcx,[rsp]
    mov [r12+32],rcx
    mov rcx,[rsp+8]
    mov [r12+40],rcx
    mov [r12+48],rax
    mov rcx,[rsp+72]
    mov [r12+56],rcx
    mov ecx,[rsp+80]
    mov [r12+64],ecx
fs_pop:
    add rsp,144
    jmp fs_done
fs_invalid:
    mov eax,-22
fs_done:
    pop r12
    pop rbx
    pop r11
    pop rsi
    mov ecx,[rsp+16]
    mov [rsi+rcx],eax
    xor eax,eax
    ret 16
.bss
.balign 16
pages: .zero 131072
.text
