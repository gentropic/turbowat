;; Independent input for E35. The first four bytes live on page zero.
(module
  (import "platform" "write" (func $write (param i32 i32) (result i32)))
  (memory (export "memory") 2 2)
  (func (export "run") (param i32) (result i32)
    (i32.store (i32.const 65532) (i32.const 0x6c6c6548))
    (i32.store (i32.const 65536) (i32.const 0x77202c6f))
    (i32.store (i32.const 65540) (i32.const 0x646c726f))
    (i32.store8 (i32.const 65544) (i32.const 33))
    (i32.ne (call $write (i32.const 65532) (i32.const 13)) (i32.const 13))))
