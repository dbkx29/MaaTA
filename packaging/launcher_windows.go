// Windows AMD64 self-contained launcher. The embedded ZIP is built locally
// from the release allowlist. No installer services or network are involved.
package main

import (
	"archive/zip"
	_ "embed"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

//go:embed bundle.zip
var bundle string
var buildID string

func unpackFile(member *zip.File, path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	in, err := member.Open()
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.CreateTemp(filepath.Dir(path), ".install-*")
	if err != nil {
		return err
	}
	defer os.Remove(out.Name())
	_, copyErr := io.Copy(out, in)
	err = out.Close()
	if copyErr != nil {
		return copyErr
	}
	if err != nil {
		return err
	}
	return os.Rename(out.Name(), path)
}

func prepare(root string) error {
	if err := os.MkdirAll(root, 0700); err != nil {
		return err
	}
	// A second double-click waits for the first extraction. Windows releases
	// the exclusive file handle automatically if the process is interrupted.
	path, err := syscall.UTF16PtrFromString(filepath.Join(root, ".install.lock"))
	if err != nil {
		return err
	}
	deadline := time.Now().Add(90 * time.Second)
	for {
		lock, err := syscall.CreateFile(path, syscall.GENERIC_WRITE, 0, nil, syscall.OPEN_ALWAYS, syscall.FILE_ATTRIBUTE_NORMAL, 0)
		if err == nil {
			defer syscall.CloseHandle(lock)
			break
		}
		if !errors.Is(err, syscall.Errno(32)) || time.Now().After(deadline) {
			return err
		}
		time.Sleep(150 * time.Millisecond)
	}
	stamp := filepath.Join(root, ".bundle-id")
	current, _ := os.ReadFile(stamp)
	if string(current) == buildID && buildID != "" {
		ready := true
		for _, name := range []string{"runtime/python.exe", "mxu.exe", "maafw/MaaFramework.dll", "interface.json", "vendor/adb/windows/adb.exe", "src/__main__.py"} {
			if _, err := os.Stat(filepath.Join(root, name)); err != nil {
				ready = false
				break
			}
		}
		if ready {
			return nil
		}
	}
	archive, err := zip.NewReader(strings.NewReader(bundle), int64(len(bundle)))
	if err != nil {
		return err
	}
	if err := os.Remove(stamp); err != nil && !os.IsNotExist(err) {
		return err
	}
	for _, member := range archive.File {
		if member.FileInfo().IsDir() {
			continue
		}
		_, relative, ok := strings.Cut(member.Name, "/")
		if !ok || !filepath.IsLocal(relative) || !member.Mode().IsRegular() {
			return fmt.Errorf("unexpected entry %q", member.Name)
		}
		if strings.HasPrefix(relative, "data/") {
			continue
		}
		if err := unpackFile(member, filepath.Join(root, relative)); err != nil {
			return err
		}
	}
	if err := os.MkdirAll(filepath.Join(root, "data"), 0700); err != nil {
		return err
	}
	return os.WriteFile(stamp, []byte(buildID), 0600)
}

func run() error {
	base, err := os.UserCacheDir()
	if err != nil {
		return err
	}
	root := filepath.Join(base, "MaaTA")
	// Reuse v0.2 data and settings without moving user files.
	if _, err := os.Stat(root); os.IsNotExist(err) {
		legacy := filepath.Join(base, "MaaTaobaoAssistant")
		if data, err := os.Stat(filepath.Join(legacy, "data")); err == nil && data.IsDir() {
			root = legacy
		}
	}
	if err = prepare(root); err != nil {
		return err
	}
	runtime := filepath.Join(root, "runtime")
	maa := filepath.Join(root, "maafw")
	os.Setenv("MAAFW_BINARY_PATH", maa)
	os.Setenv("PATH", runtime+";"+maa+";"+os.Getenv("PATH"))
	args := os.Args[1:]
	if len(args) == 0 {
		args = []string{"gui"}
	}
	cmd := exec.Command(filepath.Join(runtime, "python.exe"), append([]string{"-X", "utf8", "-B", "-u", "-m", "src"}, args...)...)
	cmd.Dir = root
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000} // CREATE_NO_WINDOW
	if len(os.Args) > 1 {
		cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	}
	return cmd.Run()
}

func main() {
	if len(os.Args) > 1 {
		// The GUI subsystem does not automatically attach to the parent console.
		syscall.NewLazyDLL("kernel32.dll").NewProc("AttachConsole").Call(0xffffffff)
	}
	if err := run(); err != nil {
		if len(os.Args) > 1 {
			fmt.Fprintln(os.Stderr, err)
			if exit, ok := err.(*exec.ExitError); ok {
				os.Exit(exit.ExitCode())
			}
		} else {
			msg, _ := syscall.UTF16PtrFromString("启动失败。请关闭已有实例，确认用户目录可写并已安装 WebView2。\n\n" + err.Error())
			title, _ := syscall.UTF16PtrFromString("MaaTA")
			syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(msg)), uintptr(unsafe.Pointer(title)), 0x10)
		}
		os.Exit(1)
	}
}
