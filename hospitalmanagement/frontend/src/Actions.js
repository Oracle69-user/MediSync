import React from 'react';

export default function ActionControls({page,row,role,run,edit,deactivate,markRead}){
  const actions=[];
  if(page==='appointments'&&['receptionist','admin'].includes(role)&&['scheduled','checked_in'].includes(row.status)){
    actions.push(<button key="checkin" onClick={()=>run(`/appointments/${row.id}/check_in/`,{},'Patient checked in.')}>Check in</button>);
    actions.push(<button key="cancel" className="danger-link" onClick={()=>run(`/appointments/${row.id}/cancel/`,{},'Appointment cancelled.')}>Cancel</button>);
  }
  if(page==='appointments'&&role==='patient'&&['scheduled','checked_in'].includes(row.status))actions.push(<button key="cancel" className="danger-link" onClick={()=>run(`/appointments/${row.id}/cancel/`,{},'Appointment cancelled.')}>Cancel</button>);
  if(page==='appointments'&&role==='doctor'&&['scheduled','checked_in'].includes(row.status))actions.push(<button key="start" className="action-link" onClick={()=>run(`/appointments/${row.id}/start/`,{},'Consultation started.')}>Start visit →</button>);
  if(page==='prescriptions'&&role==='pharmacist'&&row.status!=='dispensed')actions.push(<button key="dispense" className="action-link" onClick={()=>run(`/prescriptions/${row.id}/dispense/`,{},'Prescription dispensed and invoice created.')}>Dispense →</button>);
  if(page==='lab-requests'&&role==='lab_tech'){
    if(row.status==='requested')actions.push(<button key="collect" onClick={()=>run(`/lab-requests/${row.id}/status/`,{status:'sample_collected'},'Sample marked collected.')}>Collect sample</button>);
    if(row.status==='sample_collected')actions.push(<button key="process" onClick={()=>run(`/lab-requests/${row.id}/status/`,{status:'processing'},'Test moved to processing.')}>Start test</button>);
    if(row.status==='processing')actions.push(<button key="result" onClick={()=>{const result_text=window.prompt('Enter laboratory result');if(result_text)run(`/lab-requests/${row.id}/result/`,{result_text},'Result submitted.');}}>Enter result</button>);
    if(row.status==='completed')actions.push(<button key="verify" onClick={()=>run(`/lab-requests/${row.id}/verify/`,{},'Result verified and doctor notified.')}>Verify</button>);
  }
  if(page==='admissions'&&row.status==='admitted'&&['doctor','nurse','billing','admin'].includes(role))actions.push(<button key="discharge" className="action-link" onClick={()=>{const summary=window.prompt('Discharge summary');if(summary!==null)run(`/admissions/${row.id}/discharge/`,{summary},'Patient discharged; bed released.');}}>Discharge →</button>);
  if(page==='invoices'&&['billing','admin'].includes(role)&&Number(row.balance_due)>0)actions.push(<button key="pay" className="action-link" onClick={()=>{const amount=window.prompt(`Remaining balance Rs. ${row.balance_due}`);if(amount)run('/payments/receive/',{invoice:row.id,amount,method:'cash'},'Payment received.');}}>Receive payment →</button>);
  if(page==='notifications'&&!row.read_at)actions.push(<button key="read" onClick={markRead}>Mark read</button>);
  const editAllowed=Boolean(edit&&((role==='admin'&&['patients','appointments','staff','departments','services','schedules','medicines','batches','suppliers','lab-tests','wards','rooms','beds','admissions','vitals','nursing-notes','care-tasks','emergencies'].includes(page))||(role==='receptionist'&&['patients','appointments'].includes(page))||(role==='patient'&&page==='patients')));
  if(editAllowed)actions.push(<button key="edit" onClick={()=>edit(row)}>Edit</button>);
  const deactivateAllowed=role==='admin'&&row.is_active===true&&['staff','services','medicines','suppliers','lab-tests'].includes(page);
  if(deactivateAllowed)actions.push(<button key="deactivate" className="danger-link" onClick={()=>deactivate(row)}>Deactivate</button>);
  return actions.length?<div className="row-actions">{actions}</div>:<span className="quiet">—</span>;
}
