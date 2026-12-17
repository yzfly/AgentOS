// Native Android NDK executable. Runs only in the disposable guest, never on the build host.
// Both services bind handle zero on separate mounts and stay live until both clients finish.
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/android/binder.h>
#include <linux/android/binderfs.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { dprintf(2,"ipc failure %d: %s (%s)\n",__LINE__,#x,strerror(errno)); _exit(1); } } while (0)
static const char *const paths[] = {"/ipc/a/binder","/ipc/b/binder"};
static const uid_t ids[]={29001,29002};

static void setup(int i) {
    char p[96];
    snprintf(p,sizeof p,"/ipc/%c/binder-control",'a'+i);
    int ctl=open(p,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    CHECK(ctl>=0);
    const char *names[]={"binder","hwbinder","vndbinder"};
    for(int n=0;n<3;n++) {
        struct binderfs_device dev={0};
        strcpy(dev.name,names[n]);
        snprintf(p,sizeof p,"/ipc/%c/%s",'a'+i,names[n]);
        int r=ioctl(ctl,BINDER_CTL_ADD,&dev);
        CHECK(r==0 || errno==EEXIST);
        struct stat st;
        CHECK(!lstat(p,&st) && S_ISCHR(st.st_mode));
        if(!r) CHECK(major(st.st_rdev)==dev.major && minor(st.st_rdev)==dev.minor);
        CHECK(!chmod(p,0600) && !chown(p,ids[i],ids[i]));
        int fd=open(p,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
        struct binder_version v={0};
        CHECK(fd>=0 && ioctl(fd,BINDER_VERSION,&v)==0 && v.protocol_version==8);
        close(fd);
    }
    close(ctl);
    // Only the owner group may traverse this slot. The control node stays with root.
    snprintf(p,sizeof p,"/ipc/%c",'a'+i);
    CHECK(!chown(p,0,ids[i]) && !chmod(p,0710));
}

static int connect_slot(int i) {
    CHECK(!setgroups(0,NULL) && !setgid(ids[i]) && !setuid(ids[i]));
    CHECK(getuid()==ids[i] && geteuid()==ids[i]);
    CHECK(open(paths[1-i],O_RDWR|O_CLOEXEC)==-1 && errno==EACCES);
    int fd=open(paths[i],O_RDWR|O_CLOEXEC);
    CHECK(fd>=0);
    CHECK(mmap(NULL,1<<20,PROT_READ,MAP_PRIVATE,fd,0)!=MAP_FAILED);
    return fd;
}

static void transfer(int fd,void *out,size_t count) {
    struct binder_write_read b={.write_size=count,.write_buffer=(uintptr_t)out};
    CHECK(ioctl(fd,BINDER_WRITE_READ,&b)==0 && b.write_consumed==count);
}
static void send_value(int fd,uint32_t cmd,uint64_t value) {
    struct binder_transaction_data tx={.code=19,.data_size=sizeof value};
    tx.data.ptr.buffer=(uintptr_t)&value;
    unsigned char buf[sizeof cmd+sizeof tx];
    memcpy(buf,&cmd,sizeof cmd);
    memcpy(buf+sizeof cmd,&tx,sizeof tx);
    transfer(fd,buf,sizeof buf);
}
static uint64_t receive(int fd,uint32_t expected,uid_t peer) {
    for(;;) {
        unsigned char buf[512];
        struct binder_write_read b={.read_size=sizeof buf,.read_buffer=(uintptr_t)buf};
        CHECK(ioctl(fd,BINDER_WRITE_READ,&b)==0 && b.read_consumed<=sizeof buf);
        for(size_t pos=0;pos<b.read_consumed;) {
            uint32_t code;
            CHECK(pos+sizeof code<=b.read_consumed);
            memcpy(&code,buf+pos,sizeof code); pos+=sizeof code;
            if(code==BR_NOOP || code==BR_TRANSACTION_COMPLETE || code==BR_SPAWN_LOOPER) continue;
            CHECK(code==expected);
            struct binder_transaction_data tx;
            CHECK(pos+sizeof tx<=b.read_consumed);
            memcpy(&tx,buf+pos,sizeof tx);
            CHECK(tx.data_size==sizeof(uint64_t) && !tx.offsets_size && !(tx.flags&TF_STATUS_CODE));
            if(expected==BR_TRANSACTION) CHECK(tx.sender_euid==peer && tx.code==19);
            uint64_t value;
            memcpy(&value,(void*)(uintptr_t)tx.data.ptr.buffer,sizeof value);
            unsigned char drop[4+sizeof(binder_uintptr_t)];
            uint32_t release=BC_FREE_BUFFER;
            memcpy(drop,&release,4);memcpy(drop+4,&tx.data.ptr.buffer,sizeof(binder_uintptr_t));
            transfer(fd,drop,sizeof drop);
            return value;
        }
    }
}
static void passed(pid_t pid) {
    int status=0;
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
}
static void signal_byte(int fd) { CHECK(write(fd,"!",1)==1); }
static void await_byte(int fd) { char c; CHECK(read(fd,&c,1)==1 && c=='!'); }

int main(void) {
    CHECK(getuid()==0 && !access("/ipc/guest-test",F_OK));
    alarm(35);
    struct stat a,b;
    setup(0);setup(1);
    CHECK(!stat(paths[0],&a) && !stat(paths[1],&b) && a.st_rdev!=b.st_rdev);
    puts("PASS binderfs distinct mounts, six devices, protocol 8"); fflush(stdout);
    int ready[2],finish[2];
    CHECK(!pipe(ready) && !pipe(finish));
    pid_t services[2];
    for(int i=0;i<2;i++) {
        services[i]=fork();CHECK(services[i]>=0);
        if(!services[i]) {
            alarm(25);
            int fd=connect_slot(i);
            CHECK(!ioctl(fd,BINDER_SET_CONTEXT_MGR,0));
            uint32_t enter=BC_ENTER_LOOPER;
            transfer(fd,&enter,sizeof enter);
            signal_byte(ready[1]);
            uint64_t input=receive(fd,BR_TRANSACTION,ids[i]);
            CHECK(input==((uint64_t)ids[i]<<32)+19);
            send_value(fd,BC_REPLY,input+23);
            await_byte(finish[0]);
            _exit(0);
        }
    }
    await_byte(ready[0]);await_byte(ready[0]);
    for(int i=0;i<2;i++) {
        pid_t client=fork();CHECK(client>=0);
        if(!client) {
            alarm(15);
            int fd=connect_slot(i);
            uint64_t tag=(uint64_t)ids[i]<<32;
            send_value(fd,BC_TRANSACTION,tag+19);
            CHECK(receive(fd,BR_REPLY,ids[i])==tag+42);
            _exit(0);
        }
        passed(client);
        printf("PASS uid %u, other slot denied, private handle 0 request and reply verified\n",ids[i]);
        fflush(stdout);
    }
    signal_byte(finish[1]);signal_byte(finish[1]);
    passed(services[0]);passed(services[1]);
    puts("BINDER_IPC_OK");
    return 0;
}
