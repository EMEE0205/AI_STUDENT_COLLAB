BEGIN;

-- ============================================================================
-- ACE TeamUp - SAMPLE DATA FOR DEMONSTRATION
-- Every student, college, e-mail and event below is fictional (is_sample = true).
-- Never present this data as real users or real ACE events.
-- ============================================================================

-- ---------- Roles -----------------------------------------------------------
INSERT INTO roles (name, description) VALUES
 ('ML/AI',      'Builds models, works with data'),
 ('Frontend',   'Builds the user interface'),
 ('Backend',    'Builds APIs and databases'),
 ('UI/UX',      'Designs the experience and screens'),
 ('Presenter',  'Tells the story and presents to judges'),
 ('Researcher', 'Researches the problem and writes up findings');

-- ---------- Skills (role, is_core) -----------------------------------------
INSERT INTO skills (name, role_id, is_core)
SELECT v.name, r.id, v.is_core
FROM (VALUES
 ('Python',            'ML/AI',      true),
 ('Machine Learning',  'ML/AI',      true),
 ('Data Analysis',     'ML/AI',      false),
 ('Deep Learning',     'ML/AI',      false),
 ('NLP',               'ML/AI',      false),
 ('React',             'Frontend',   true),
 ('JavaScript',        'Frontend',   true),
 ('HTML/CSS',          'Frontend',   false),
 ('TypeScript',        'Frontend',   false),
 ('Node.js',           'Backend',    true),
 ('SQL',               'Backend',    true),
 ('REST APIs',         'Backend',    true),
 ('Django',            'Backend',    false),
 ('Figma',             'UI/UX',      true),
 ('UI Design',         'UI/UX',      true),
 ('User Research',     'UI/UX',      false),
 ('Prototyping',       'UI/UX',      false),
 ('Public Speaking',   'Presenter',  true),
 ('Slide Design',      'Presenter',  true),
 ('Storytelling',      'Presenter',  false),
 ('Literature Review', 'Researcher', true),
 ('Technical Writing', 'Researcher', true),
 ('Market Research',   'Researcher', false)
) AS v(name, role_name, is_core)
JOIN roles r ON r.name = v.role_name;

-- ---------- Sample events ---------------------------------------------------
INSERT INTO events (name, theme, themes, start_date, end_date, registration_deadline, team_size_min, team_size_max, is_sample) VALUES
 ('AI for Healthcare Hackathon (sample event)', 'AI for healthcare',
  ARRAY['healthcare','ai','data'], DATE '2026-12-12', DATE '2026-12-13', DATE '2026-12-05', 3, 5, true),
 ('Smart Campus Challenge (sample event)', 'Technology for campuses',
  ARRAY['education','iot','web'], DATE '2027-01-09', DATE '2027-01-10', DATE '2027-01-02', 3, 5, true),
 ('Green Tech Innovation Sprint (sample event)', 'Sustainability',
  ARRAY['sustainability','data','mobile'], DATE '2027-01-23', DATE '2027-01-24', DATE '2027-01-16', 2, 4, true);

INSERT INTO event_required_skills (event_id, skill_id)
SELECT e.id, s.id
FROM events e
JOIN skills s ON s.name IN ('Python','Machine Learning','React','JavaScript','Figma','UI Design',
                            'Public Speaking','Slide Design','SQL','REST APIs')
WHERE e.name LIKE 'AI for Healthcare%';

INSERT INTO event_required_skills (event_id, skill_id)
SELECT e.id, s.id
FROM events e
JOIN skills s ON s.name IN ('React','JavaScript','Node.js','SQL','Figma','UI Design',
                            'Public Speaking','Technical Writing')
WHERE e.name LIKE 'Smart Campus%';

INSERT INTO event_required_skills (event_id, skill_id)
SELECT e.id, s.id
FROM events e
JOIN skills s ON s.name IN ('Python','Data Analysis','React','Figma','Market Research','Public Speaking')
WHERE e.name LIKE 'Green Tech%';

-- ---------- Sample students (16, all fictional) -----------------------------
INSERT INTO students (id, name, email, college, email_verified, phone, bio, visibility,
                      projects_count, competitions_count, is_sample) VALUES
 ('00000000-0000-0000-0000-000000000001','Arjun Kumar',   'arjun@sample-a.ac.in',  'Sample Institute of Technology A', false,'+91 90000 00001','ML student with a healthcare model idea.','everyone',3,2,true),
 ('00000000-0000-0000-0000-000000000002','Priya Sharma',  'priya@sample-b.ac.in',  'Sample Engineering College B',     false,'+91 90000 00002','Frontend developer who loves clean UIs.','everyone',4,1,true),
 ('00000000-0000-0000-0000-000000000003','Meera Nair',    'meera@sample-c.ac.in',  'Sample College of Design C',       false,'+91 90000 00003','UI/UX designer, prototypes in Figma.','everyone',5,2,true),
 ('00000000-0000-0000-0000-000000000004','Kiran Raj',     'kiran@sample-d.ac.in',  'Sample University D',              false,'+91 90000 00004','Research and presentations.','everyone',2,3,true),
 ('00000000-0000-0000-0000-000000000005','Rahul Verma',   'rahul@sample-e.ac.in',  'Sample Institute of Technology E', false,'+91 90000 00005','Deep learning enthusiast.','everyone',4,2,true),
 ('00000000-0000-0000-0000-000000000006','Divya Menon',   'divya@sample-b.ac.in',  'Sample Engineering College B',     false,'+91 90000 00006','Backend and databases.','everyone',5,1,true),
 ('00000000-0000-0000-0000-000000000007','Sanjay Iyer',   'sanjay@sample-f.ac.in', 'Sample College F',                 false,'+91 90000 00007','Frontend, weekday evenings only.','everyone',2,0,true),
 ('00000000-0000-0000-0000-000000000008','Anita Das',     'anita@sample-c.ac.in',  'Sample College of Design C',       false,'+91 90000 00008','Learning UI design.','everyone',2,0,true),
 ('00000000-0000-0000-0000-000000000009','Vikram Singh',  'vikram@sample-a.ac.in', 'Sample Institute of Technology A', false,'+91 90000 00009','Presenter and storyteller.','everyone',1,2,true),
 ('00000000-0000-0000-0000-000000000010','Nisha Patel',   'nisha@sample-d.ac.in',  'Sample University D',              false,'+91 90000 00010','NLP projects.','everyone',3,1,true),
 ('00000000-0000-0000-0000-000000000011','Farhan Ali',    'farhan@sample-e.ac.in', 'Sample Institute of Technology E', false,'+91 90000 00011','Backend learner.','everyone',2,0,true),
 ('00000000-0000-0000-0000-000000000012','Lakshmi Rao',   'lakshmi@sample-f.ac.in','Sample College F',                 false,'+91 90000 00012','Researcher and technical writer.','everyone',3,1,true),
 ('00000000-0000-0000-0000-000000000013','Ravi Teja',     'ravi@sample-b.ac.in',   'Sample Engineering College B',     false,'+91 90000 00013','Hidden profile (privacy test).','hidden',4,2,true),
 ('00000000-0000-0000-0000-000000000014','Sneha Pillai',  'sneha@sample-a.ac.in', 'Sample Institute of Technology A', false,'+91 90000 00014','Beginner frontend.','everyone',1,0,true),
 ('00000000-0000-0000-0000-000000000015','Imran Khan',    'imran@sample-d.ac.in',  'Sample University D',              false,'+91 90000 00015','Backend developer.','everyone',4,1,true),
 ('00000000-0000-0000-0000-000000000016','Pooja Reddy',   'pooja@sample-c.ac.in',  'Sample College of Design C',       false,'+91 90000 00016','Designer, weekdays only.','event_only',3,1,true);

-- Skills: (student, skill, level, proof_link)
INSERT INTO student_skills (student_id, skill_id, level, proof_link)
SELECT v.sid::uuid, s.id, v.lvl::skill_level, v.proof
FROM (VALUES
 -- 01 Arjun (ML/AI)
 ('00000000-0000-0000-0000-000000000001','Python','advanced','https://github.com/sample-user/arjun-ml'),
 ('00000000-0000-0000-0000-000000000001','Machine Learning','advanced','https://github.com/sample-user/arjun-ml'),
 ('00000000-0000-0000-0000-000000000001','Data Analysis','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000001','Public Speaking','beginner',NULL),
 -- 02 Priya (Frontend)
 ('00000000-0000-0000-0000-000000000002','React','advanced','https://github.com/sample-user/priya-react'),
 ('00000000-0000-0000-0000-000000000002','JavaScript','advanced','https://github.com/sample-user/priya-react'),
 ('00000000-0000-0000-0000-000000000002','HTML/CSS','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000002','UI Design','beginner',NULL),
 -- 03 Meera (UI/UX)
 ('00000000-0000-0000-0000-000000000003','Figma','advanced','https://example.com/sample-portfolio/meera'),
 ('00000000-0000-0000-0000-000000000003','UI Design','advanced','https://example.com/sample-portfolio/meera'),
 ('00000000-0000-0000-0000-000000000003','Prototyping','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000003','User Research','intermediate',NULL),
 -- 04 Kiran (Researcher + Presenter)
 ('00000000-0000-0000-0000-000000000004','Public Speaking','advanced',NULL),
 ('00000000-0000-0000-0000-000000000004','Slide Design','advanced',NULL),
 ('00000000-0000-0000-0000-000000000004','Literature Review','advanced',NULL),
 ('00000000-0000-0000-0000-000000000004','Technical Writing','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000004','Storytelling','intermediate',NULL),
 -- 05 Rahul (second ML student: duplicate skills)
 ('00000000-0000-0000-0000-000000000005','Python','advanced','https://github.com/sample-user/rahul-dl'),
 ('00000000-0000-0000-0000-000000000005','Machine Learning','advanced',NULL),
 ('00000000-0000-0000-0000-000000000005','Deep Learning','advanced',NULL),
 -- 06 Divya (Backend)
 ('00000000-0000-0000-0000-000000000006','Node.js','advanced','https://github.com/sample-user/divya-api'),
 ('00000000-0000-0000-0000-000000000006','SQL','advanced',NULL),
 ('00000000-0000-0000-0000-000000000006','REST APIs','advanced',NULL),
 ('00000000-0000-0000-0000-000000000006','Django','intermediate',NULL),
 -- 07 Sanjay (Frontend, weekdays)
 ('00000000-0000-0000-0000-000000000007','React','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000007','JavaScript','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000007','TypeScript','intermediate',NULL),
 -- 08 Anita (UI/UX learner)
 ('00000000-0000-0000-0000-000000000008','Figma','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000008','UI Design','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000008','User Research','beginner',NULL),
 -- 09 Vikram (Presenter)
 ('00000000-0000-0000-0000-000000000009','Public Speaking','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000009','Storytelling','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000009','Slide Design','beginner',NULL),
 -- 10 Nisha (NLP)
 ('00000000-0000-0000-0000-000000000010','Python','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000010','Machine Learning','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000010','NLP','intermediate',NULL),
 -- 11 Farhan (Backend learner)
 ('00000000-0000-0000-0000-000000000011','SQL','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000011','REST APIs','intermediate',NULL),
 ('00000000-0000-0000-0000-000000000011','Node.js','beginner',NULL),
 -- 12 Lakshmi (Researcher)
 ('00000000-0000-0000-0000-000000000012','Literature Review','advanced',NULL),
 ('00000000-0000-0000-0000-000000000012','Technical Writing','advanced',NULL),
 ('00000000-0000-0000-0000-000000000012','Market Research','advanced',NULL),
 -- 13 Ravi (hidden profile)
 ('00000000-0000-0000-0000-000000000013','React','advanced',NULL),
 ('00000000-0000-0000-0000-000000000013','JavaScript','advanced',NULL),
 -- 14 Sneha (beginner frontend)
 ('00000000-0000-0000-0000-000000000014','React','beginner',NULL),
 ('00000000-0000-0000-0000-000000000014','JavaScript','beginner',NULL),
 ('00000000-0000-0000-0000-000000000014','HTML/CSS','beginner',NULL),
 -- 15 Imran (Backend)
 ('00000000-0000-0000-0000-000000000015','SQL','advanced',NULL),
 ('00000000-0000-0000-0000-000000000015','REST APIs','advanced',NULL),
 ('00000000-0000-0000-0000-000000000015','Django','advanced',NULL),
 -- 16 Pooja (Designer, weekdays)
 ('00000000-0000-0000-0000-000000000016','Figma','advanced',NULL),
 ('00000000-0000-0000-0000-000000000016','UI Design','advanced',NULL)
) AS v(sid, sk, lvl, proof)
JOIN skills s ON s.name = v.sk;

-- Preferred roles
INSERT INTO student_preferred_roles (student_id, role_id)
SELECT v.sid::uuid, r.id
FROM (VALUES
 ('00000000-0000-0000-0000-000000000001','ML/AI'),
 ('00000000-0000-0000-0000-000000000002','Frontend'),
 ('00000000-0000-0000-0000-000000000003','UI/UX'),
 ('00000000-0000-0000-0000-000000000004','Presenter'),
 ('00000000-0000-0000-0000-000000000004','Researcher'),
 ('00000000-0000-0000-0000-000000000005','ML/AI'),
 ('00000000-0000-0000-0000-000000000006','Backend'),
 ('00000000-0000-0000-0000-000000000007','Frontend'),
 ('00000000-0000-0000-0000-000000000008','UI/UX'),
 ('00000000-0000-0000-0000-000000000009','Presenter'),
 ('00000000-0000-0000-0000-000000000010','ML/AI'),
 ('00000000-0000-0000-0000-000000000011','Backend'),
 ('00000000-0000-0000-0000-000000000012','Researcher'),
 ('00000000-0000-0000-0000-000000000013','Frontend'),
 ('00000000-0000-0000-0000-000000000014','Frontend'),
 ('00000000-0000-0000-0000-000000000015','Backend'),
 ('00000000-0000-0000-0000-000000000016','UI/UX')
) AS v(sid, rname)
JOIN roles r ON r.name = v.rname;

-- Availability and interests
INSERT INTO student_preferences (student_id, interests, weekdays, weekends, hours_per_week) VALUES
 ('00000000-0000-0000-0000-000000000001', ARRAY['healthcare','ai'],            false, true,  10),
 ('00000000-0000-0000-0000-000000000002', ARRAY['ai','web'],                   false, true,   8),
 ('00000000-0000-0000-0000-000000000003', ARRAY['healthcare','education'],     true,  true,   6),
 ('00000000-0000-0000-0000-000000000004', ARRAY['healthcare','sustainability'],true,  false,  5),
 ('00000000-0000-0000-0000-000000000005', ARRAY['ai','data'],                  false, true,  12),
 ('00000000-0000-0000-0000-000000000006', ARRAY['web','data'],                 true,  true,  10),
 ('00000000-0000-0000-0000-000000000007', ARRAY['web','education'],            true,  false,  6),
 ('00000000-0000-0000-0000-000000000008', ARRAY['education'],                  false, true,   4),
 ('00000000-0000-0000-0000-000000000009', ARRAY['healthcare'],                 false, true,   5),
 ('00000000-0000-0000-0000-000000000010', ARRAY['ai','healthcare'],            true,  true,   8),
 ('00000000-0000-0000-0000-000000000011', ARRAY['web'],                        false, true,   6),
 ('00000000-0000-0000-0000-000000000012', ARRAY['healthcare','data'],          false, true,   7),
 ('00000000-0000-0000-0000-000000000013', ARRAY['web'],                        false, true,   8),
 ('00000000-0000-0000-0000-000000000014', ARRAY['web'],                        false, true,   3),
 ('00000000-0000-0000-0000-000000000015', ARRAY['data','web'],                 true,  true,   9),
 ('00000000-0000-0000-0000-000000000016', ARRAY['education','healthcare'],     true,  false,  8);

INSERT INTO notification_settings (student_id)
SELECT id FROM students;

-- ---------- One sample team (matches the demo scenario) ---------------------
-- "Team Neural Nest": Arjun (lead, ML/AI) + Priya (Frontend) + Meera (UI/UX).
-- Still needed: Presenter and Backend.
INSERT INTO teams (id, event_id, name, goal, max_size, created_by)
SELECT '10000000-0000-0000-0000-000000000001', e.id, 'Team Neural Nest (sample)',
       'Build an AI health-assistant prototype', 5,
       '00000000-0000-0000-0000-000000000001'
FROM events e WHERE e.name LIKE 'AI for Healthcare%';

INSERT INTO team_members (team_id, event_id, student_id, role_id, is_lead)
SELECT '10000000-0000-0000-0000-000000000001', t.event_id, v.sid::uuid, r.id, v.lead
FROM (VALUES
 ('00000000-0000-0000-0000-000000000001','ML/AI',    true),
 ('00000000-0000-0000-0000-000000000002','Frontend', false),
 ('00000000-0000-0000-0000-000000000003','UI/UX',    false)
) AS v(sid, rname, lead)
JOIN roles r ON r.name = v.rname
JOIN teams t ON t.id = '10000000-0000-0000-0000-000000000001';

INSERT INTO team_needed_roles (team_id, role_id)
SELECT '10000000-0000-0000-0000-000000000001', r.id
FROM roles r WHERE r.name IN ('Presenter','Backend');

INSERT INTO team_tasks (team_id, title, owner_id, status) VALUES
 ('10000000-0000-0000-0000-000000000001','Train the baseline model','00000000-0000-0000-0000-000000000001','done'),
 ('10000000-0000-0000-0000-000000000001','Build the main screens','00000000-0000-0000-0000-000000000002','in_progress'),
 ('10000000-0000-0000-0000-000000000001','Design the flow in Figma','00000000-0000-0000-0000-000000000003','in_progress'),
 ('10000000-0000-0000-0000-000000000001','Draft the pitch outline',NULL,'todo');

INSERT INTO team_links (team_id, label, url) VALUES
 ('10000000-0000-0000-0000-000000000001','WhatsApp group (sample)','https://example.com/sample-whatsapp'),
 ('10000000-0000-0000-0000-000000000001','Drive folder (sample)','https://example.com/sample-drive');

INSERT INTO checklists (id, team_id, title) VALUES
 ('20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','Demo day preparation (sample)');

INSERT INTO checklist_items (id, checklist_id, text, done, done_by, assignee_id, due_date, position) VALUES
 ('20000000-0000-0000-0000-000000000011','20000000-0000-0000-0000-000000000001',
  'Confirm the demo flow',true,'00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000002',
  DATE '2027-01-03',0),
 ('20000000-0000-0000-0000-000000000012','20000000-0000-0000-0000-000000000001',
  'Prepare the final slides',false,NULL,'00000000-0000-0000-0000-000000000003',DATE '2027-01-05',1);

INSERT INTO team_notes (id, team_id, title, body, updated_by) VALUES
 ('20000000-0000-0000-0000-000000000021','10000000-0000-0000-0000-000000000001',
  'Prototype decisions (sample)','Keep the first demo focused on the core health-assistant flow.',
  '00000000-0000-0000-0000-000000000001');

COMMIT;
