;; Ask for one name. Only printable bytes before CR/LF belong to the greeting.
(module
  (import "platform" "write" (func $write (param i32 i32) (result i32)))
  (import "platform" "read" (func $read (param i32 i32) (result i32)))
  (memory (export "memory") 2 2)
  (func (export "run") (param i32) (result i32)
    (local $n i32) (local $i i32) (local $c i32) (local $status i32)
    (i32.store (i32.const 0) (i32.const 0x656d614e)) ;; Name
    (i32.store (i32.const 4) (i32.const 0x203f))
    (local.set $status (i32.ne (call $write (i32.const 0) (i32.const 6)) (i32.const 6)))
    (if (i32.eqz (local.get $status)) (then
      (local.set $n (call $read (i32.const 65534) (i32.const 64)))
      (local.set $status (i32.lt_s (local.get $n) (i32.const 0)))
      (block (loop
        (br_if 1 (i32.eqz (i32.lt_s (local.get $i) (local.get $n))))
        (local.set $c (i32.load8_u (i32.add (i32.const 65534) (local.get $i))))
        (if (i32.or (i32.lt_s (local.get $c) (i32.const 32))
                    (i32.gt_s (local.get $c) (i32.const 126)))
          (then (local.set $n (local.get $i)))
          (else (local.set $i (i32.add (local.get $i) (i32.const 1)))))
        (br 0)))
      (if (local.get $i) (then
        (i32.store (i32.const 65530) (i32.const 0x202c6948)) ;; Hi,
        (i32.store8 (i32.add (i32.const 65534) (local.get $i)) (i32.const 33))
        (local.set $n (i32.add (local.get $i) (i32.const 5)))
        (local.set $status (i32.ne (call $write (i32.const 65530) (local.get $n))
                                   (local.get $n)))))))
    (local.get $status)))
