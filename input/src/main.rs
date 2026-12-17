//! Dianmo's real input state machine, with a Linux text sink and a dictionary
//! provider in the GTK process. No keystroke logs, temp files or network.
use dianmo_core::*;
use std::io::{self, Write};
use std::process;
fn read_line()->String {
    let mut s=String::new();
    if io::stdin().read_line(&mut s).unwrap_or(0)==0 {process::exit(0)}
    s.trim_end_matches('\n').to_owned()
}
fn reply(s:&str) {
    println!("{s}");
    io::stdout().flush().unwrap();
}
struct Linux {
    schema:Schema,
    raw:String,
    choices:Vec<(usize,String)>,
    shown:String,
    upper:bool,
}
impl Linux {
    fn update(&mut self,commit:Option<String>)->Snapshot{
        self.choices.clear();
        self.shown.clear();
        if !self.raw.is_empty(){
            reply(&format!("?\t{}",self.raw));
            let data=read_line();
            let mut row=data.split('\t');
            self.shown=row.next().unwrap().to_owned();
            for field in row.take(96){
                if let Some((len,word))=field.split_once(':'){
                    let n=len.parse().unwrap_or(0);
                    if n>0 && n<=self.raw.len() && !word.is_empty(){self.choices.push((n,word.to_owned()))}
                }
            }
            if self.shown.is_empty(){self.shown=self.raw.clone();}
        }
        Snapshot{preedit:self.shown.clone(),candidates:self.candidates(0,96),commit}
    }
}
impl Engine for Linux {
    fn schema(&self)->Schema {self.schema}
    fn set_schema(&mut self,s:Schema){self.schema=s;self.clear();}
    fn input(&mut self,c:char)->Snapshot{
        if self.raw.len()<96 {self.raw.push(if self.upper{c.to_ascii_uppercase()}else{c});}
        self.update(None)
    }
    fn backspace(&mut self)->Snapshot{self.raw.pop();self.update(None)}
    fn select(&mut self,i:usize)->Snapshot{
        if let Some((n,s))=self.choices.get(i).cloned(){
            self.raw.drain(..n);
            self.update(Some(s))
        }else{self.snapshot()}
    }
    fn commit_raw(&mut self)->Snapshot{
        let text=std::mem::take(&mut self.raw);
        self.update(Some(text))
    }
    fn clear(&mut self)->Snapshot{self.raw.clear();self.update(None)}
    fn candidates(&mut self,start:usize,count:usize)->Vec<Candidate>{
        self.choices.iter().skip(start).take(count).map(|(_,s)|Candidate::new(s)).collect()
    }
    fn snapshot(&mut self)->Snapshot{
        Snapshot{preedit:self.shown.clone(),candidates:self.candidates(0,96),commit:None}
    }
}
#[derive(Default)]
struct Sink {text:String,edit:String}
impl TextSink for Sink {
    fn commit_text(&mut self,s:&str){self.text.push_str(s);}
    fn send_key(&mut self,k:EditKey){self.edit=format!("{k:?}");}
    fn send_chord(&mut self,_:KeyChord){unreachable!("Handled by GTK")}
    fn key_event(&mut self,_:KeyCode,_:bool){unreachable!("Handled by GTK")}
}
fn main(){
    let engine=Linux{schema:Schema::Pinyin,raw:String::new(),shown:String::new(),choices:vec![],upper:false};
    let mut ctrl=InputController::new(engine,Sink::default());
    loop{
        let cmd=read_line();
        let action=match cmd.as_str(){
            "clear"=>Action::ClearComposition,
            "space"=>Action::Space,
            "back"=>Action::Backspace,
            "enter"=>Action::Enter,
            "t9"=>Action::SetSchema(Schema::T9),
            "abc"=>Action::SetSchema(Schema::Pinyin),
            _ if cmd.starts_with("pick ")=>Action::Select(cmd[5..].parse().unwrap_or(usize::MAX)),
            _ if cmd.starts_with("text ")=>Action::Text(cmd[5..].to_string()),
            _ if cmd.len()==1=>{
                let c=cmd.chars().next().unwrap();
                ctrl.engine_mut().upper=c.is_ascii_uppercase();
                Action::Char(c.to_ascii_lowercase())
            }
            _=>Action::ClearComposition,
        };
        ctrl.handle(action);
        let result=std::mem::take(ctrl.sink_mut());
        let s=ctrl.state();
        let mut fields=vec!["=".to_owned(),result.text,result.edit,s.preedit.clone()];
        fields.extend(s.candidates.iter().map(|c|c.text.clone()));
        reply(&fields.join("\t"));
    }
}
