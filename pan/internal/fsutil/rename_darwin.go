package fsutil

import (
	"errors"
	"golang.org/x/sys/unix"
	"os"
)

// 测试里替换，模拟不认防覆盖标志的文件系统。
var renameNoReplace = func(src, dst string) error {
	return unix.RenamexNp(src, dst, unix.RENAME_EXCL)
}

// RenameNew（Mac，本 Fork 加的）：APFS、HFS+ 用原子防覆盖改名。exFAT、部分网络盘不认这个标志，
// 这时先确认目标不存在再普通改名，和 rename_linux.go 一样。
func RenameNew(src, dst string) error {
	err := renameNoReplace(src, dst)
	if errors.Is(err, unix.EINVAL) || errors.Is(err, unix.ENOSYS) || errors.Is(err, unix.ENOTSUP) {
		if _, statErr := os.Lstat(dst); statErr == nil {
			err = unix.EEXIST
		} else if !os.IsNotExist(statErr) {
			return statErr
		} else {
			return os.Rename(src, dst)
		}
	}
	if err != nil {
		return &os.LinkError{Op: "rename", Old: src, New: dst, Err: err}
	}
	return nil
}
