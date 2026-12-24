.intel_syntax noprefix
.text
// R9 holds the allocation base. R11 points at the saved entry RBP.
// Frame cursors live below R11 and disappear even on a trap unwind.
jmp boot
trap:
    mov rsp,r11
    mov rax,0x100000000
    pop rbp
    ret

.macro select_unit base,pages
    mov rsi,\base
    add rsi,r9
    mov r10d,[rsi-4]
    add r10d,\pages
.endm

.macro restore pages
    pop rsi
    mov r10d,[rsi-4]
    add r10d,\pages
    leave
.endm

.macro direct base,pages,dst,caller,entry,bytes
    cmp qword ptr [r11-\dst],0
    jne trap
    push rbp
    mov rbp,rsp
    push rsi
.if \bytes
    mov ecx,\bytes
1:  push qword ptr [rbp+rcx+8]
    sub ecx,8
    jnz 1b
.endif
    select_unit \base,\pages
    call \entry
    restore \caller
    pop rcx
    add rsp,\bytes
    jmp rcx
.endm

// Addresses in Wasm slots have only 32 significant bits. The maximum
// start values were computed from checked, per-unit frame partitions.
.macro area base,pages,dst,caller,entry,src,output,total,srcmax,dstmax
    push rbp
    mov rbp,rsp
    push rsi
    mov eax,[rbp+24]
    test al,3
    jnz trap
    cmp eax,\srcmax
    ja trap
    cmp eax,[r11-\src]
    jb trap
    xor ecx,ecx
.if \total != \output
    lea ecx,[rax+\output]
.endif
    cmp ecx,[rbp+16]
    jne trap
    mov edx,[r11-\dst]
    cmp edx,\dstmax
    ja trap
    push qword ptr [r11-\src]
    push rdx
    lea ecx,[rax+\total]
    mov [r11-\src],ecx
    lea ecx,[rdx+\total]
    mov [r11-\dst],ecx

    lea r8,[rsi+rax]
    select_unit \base,\pages
    lea rdi,[rsi+rdx]
    xor eax,eax
    mov ecx,\output
    cld
    rep stosb
    push rdx
.if \total != \output
    lea rax,[rdx+\output]
    push rax
    push rsi
    lea rsi,[r8+\output]
    mov ecx,\total-\output
    rep movsb
    pop rsi
.else
    push 0
.endif
    call \entry
    pop rdx
    mov [r11-\dst],rdx
    pop qword ptr [r11-\src]
    test eax,eax
    jnz 1f
    add rsi,rdx
    mov edi,[rbp+24]
    add rdi,[rbp-8]
    mov ecx,\output
    rep movsb
1:  restore \caller
    ret 16
.endm
