// Raw callable 8086 filter on stdin, DOS executable on stdout.
require('./filter')('pack86', code => console.error('Packager error', code));
