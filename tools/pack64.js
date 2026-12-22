// Trusted raw System V filter on stdin, standalone Linux ELF on stdout.
require('./filter')('pack64', code => console.error('ELF packager error', code));
